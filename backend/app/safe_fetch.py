"""Download a document from a pasted link without letting the link reach anything private.

Fetching a URL that a user supplies is a server-side request forgery (SSRF) risk:
the link could point at this server, the office network or a cloud metadata service.
Every request here is checked like this:

- https only, port 443 only, no user:password@ in the address, no internal names
  (localhost, *.local, *.internal, single-label hosts)
- the host name is resolved once by us; *every* address it returns must be a public
  internet address (private, loopback, link-local, carrier-grade NAT, multicast,
  reserved and IPv6 forms that embed them are all refused)
- the connection goes to exactly the address that was checked, so DNS rebinding
  (a second lookup that returns 127.0.0.1) can't happen; the TLS certificate is
  still verified against the real host name
- redirects are followed by hand, at most MAX_REDIRECTS, and each hop is checked again
- no cookies, credentials, Referer or proxy settings are ever sent or used
- size and time are capped while streaming; compressed responses are not accepted
"""
from __future__ import annotations

import base64
import ipaddress
import re
import socket
import ssl
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

import certifi
import httpcore
import httpx

from . import config

MAX_REDIRECTS = 3
TOTAL_TIMEOUT = 15.0
STEP_TIMEOUT = 8.0
MAX_BYTES = config.MAX_UPLOAD_BYTES
MAX_HTML_BYTES = 512 * 1024  # a web page is only read far enough to recognise it
# An honest identity: bot protection blocks clients that claim to be a browser but aren't.
USER_AGENT = "VeriGuard-LinkCheck/1.0 (document safety scan)"
INTERNAL_SUFFIXES = (".local", ".localhost", ".internal", ".intranet", ".lan", ".home",
                     ".corp", ".home.arpa", ".localdomain", ".test", ".invalid", ".example")
NAT64 = ipaddress.ip_network("64:ff9b::/96")


class FetchBlocked(Exception):
    """The link is not allowed to be fetched. The message is safe to show the user."""


class FetchFailed(Exception):
    """The download did not work. The message is safe to show the user."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class TooLarge(FetchFailed):
    pass


@dataclass
class Fetched:
    data: bytes
    final_url: str
    content_type: str
    filename: str | None
    redirects: list[str] = field(default_factory=list)
    truncated: bool = False  # True for web pages read only partly


# ------------------------------------------------------------------ address checks


def is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip.sixtofour:
            ip = ip.sixtofour
        elif ip.teredo:
            ip = ip.teredo[1]
        elif ip in NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback
                                 or ip.is_link_local or ip.is_private or ip.is_unspecified)


def check_url(url: str) -> str:
    """Validate and normalise a URL (IDNA host). Raises FetchBlocked."""
    url = url.strip()
    if len(url) > 2048:
        raise FetchBlocked("The link is too long.")
    try:
        u = httpx.URL(url)
    except Exception as e:
        raise FetchBlocked("That doesn't look like a valid web address.") from e
    if u.scheme != "https":
        raise FetchBlocked("Only secure (https://) links are downloaded. An http:// link can be "
                           "tampered with on the way, so it isn't opened.")
    if u.userinfo:
        raise FetchBlocked("The link hides its real destination behind a user name ('@' trick).")
    host = (u.host or "").lower().rstrip(".")
    if not host:
        raise FetchBlocked("The link has no website name.")
    if u.port not in (None, 443):
        raise FetchBlocked("The link uses an unusual network port, so it isn't opened.")
    try:
        ipaddress.ip_address(host.strip("[]"))
        literal = True
    except ValueError:
        literal = False
    if literal:
        if not is_public_ip(host.strip("[]")):
            raise FetchBlocked("The link points to a private or internal network address.")
    elif "." not in host or host == "localhost" or host.endswith(INTERNAL_SUFFIXES):
        raise FetchBlocked("The link points to an internal network name.")
    return str(u)


def resolve_public(host: str, port: int) -> str:
    """Resolve host and return one address to connect to, if *all* its addresses are public."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise FetchFailed("The website's name could not be found. The link may be fake or expired.") from e
    addresses = list(dict.fromkeys(info[4][0] for info in infos))
    if not addresses:
        raise FetchFailed("The website's name could not be found.")
    if not all(is_public_ip(a) for a in addresses):
        raise FetchBlocked("The link points to a private or internal network address.")
    return sorted(addresses, key=lambda a: ":" in a)[0]  # prefer IPv4


class _PublicOnlyBackend(httpcore.NetworkBackend):
    """Connects only to addresses that passed resolve_public()."""

    def __init__(self) -> None:
        self._inner = httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if port != 443:
            raise FetchBlocked("The link uses an unusual network port, so it isn't opened.")
        ip = resolve_public(host, port)
        return self._inner.connect_tcp(ip, port, timeout=timeout, local_address=local_address,
                                       socket_options=socket_options)

    def connect_unix_socket(self, *args, **kwargs):
        raise FetchBlocked("Local connections are not allowed.")

    def sleep(self, seconds: float) -> None:
        self._inner.sleep(seconds)


def _ssl_context() -> ssl.SSLContext:
    # Mozilla's trusted roots (as used by browsers) plus the operating system's store.
    # Certificates and host names are always verified.
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.load_default_certs()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


# ------------------------------------------------------------------ share links


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def direct_download(url: str) -> tuple[str, str | None]:
    """Turn a cloud-storage share page into a direct file download, when we know how.

    Only exact official hosts are rewritten, and only to the same provider.
    """
    parts = urlsplit(url)
    host, path = _host(url), parts.path
    query = parse_qs(parts.query)
    if host == "drive.google.com":
        m = re.search(r"/file/d/([\w-]{10,})", path)
        file_id = m.group(1) if m else (query.get("id") or [None])[0]
        if file_id and re.fullmatch(r"[\w-]{10,200}", file_id):
            return f"https://drive.google.com/uc?export=download&id={file_id}", "Google Drive"
        return url, "Google Drive"
    if host == "docs.google.com":
        m = re.match(r"/(document|spreadsheets|presentation)/d/([\w-]{10,200})", path)
        if m:
            kind, doc_id = m.groups()
            suffix = "export/pdf" if kind == "presentation" else "export?format=pdf"
            return f"https://docs.google.com/{kind}/d/{doc_id}/{suffix}", "Google Docs"
        return url, "Google Docs"
    if host in ("www.dropbox.com", "dropbox.com"):
        query["dl"] = ["1"]
        return urlunsplit(("https", "www.dropbox.com", path, urlencode(query, doseq=True), "")), "Dropbox"
    if host in ("1drv.ms", "onedrive.live.com"):
        token = base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")
        return f"https://api.onedrive.com/v1.0/shares/u!{token}/root/content", "OneDrive"
    if host.endswith(".sharepoint.com"):
        query["download"] = ["1"]
        return urlunsplit(("https", host, path, urlencode(query, doseq=True), "")), "SharePoint / OneDrive"
    if host in ("wetransfer.com", "we.tl") or host.endswith(".wetransfer.com"):
        return url, "WeTransfer"
    return url, None


# ------------------------------------------------------------------ download


def _filename(disposition: str) -> str | None:
    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]{1,200})", disposition, re.I)
    if not m:
        return None
    name = re.sub(r"[^\w .()-]", "_", m.group(1).strip())[:120]
    return name or None


def fetch(url: str) -> Fetched:
    """Download url into memory, following at most MAX_REDIRECTS checked redirects."""
    deadline = time.monotonic() + TOTAL_TIMEOUT
    redirects: list[str] = []
    current = check_url(url)
    with httpcore.ConnectionPool(ssl_context=_ssl_context(), network_backend=_PublicOnlyBackend(),
                                 max_connections=2, retries=0, http2=False) as pool:
        for _ in range(MAX_REDIRECTS + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise FetchFailed("The website took too long to respond.")
            t = min(STEP_TIMEOUT, remaining)
            headers = [(b"User-Agent", USER_AGENT.encode()), (b"Accept", b"*/*"),
                       (b"Accept-Encoding", b"identity"), (b"Accept-Language", b"en-ZA,en;q=0.8")]
            try:
                with pool.stream("GET", current, headers=headers,
                                 extensions={"timeout": {"connect": t, "read": t, "write": t, "pool": t}}) as r:
                    h = {k.decode("latin-1").lower(): v.decode("latin-1", "replace") for k, v in r.headers}
                    if r.status in (301, 302, 303, 307, 308):
                        location = h.get("location", "")
                        if not location:
                            raise FetchFailed("The website sent a broken redirect.")
                        current = check_url(urljoin(current, location))
                        redirects.append(current)
                        continue
                    if r.status != 200:
                        raise FetchFailed(_status_message(r.status), status=r.status)
                    ctype = h.get("content-type", "").split(";")[0].strip().lower()
                    if h.get("content-encoding", "identity").lower() not in ("identity", ""):
                        raise FetchFailed("The website sent the file in a compressed form that isn't accepted.")
                    is_html = ctype in ("text/html", "application/xhtml+xml")
                    limit = MAX_HTML_BYTES if is_html else MAX_BYTES
                    declared = h.get("content-length", "")
                    if declared.isdigit() and int(declared) > limit and not is_html:
                        raise TooLarge(f"The file is larger than {MAX_BYTES // 2**20}MB.")
                    buf = bytearray()
                    truncated = False
                    for chunk in r.iter_stream():
                        buf += chunk
                        if len(buf) > limit:
                            if is_html:
                                truncated = True
                                buf = buf[:limit]
                                break
                            raise TooLarge(f"The file is larger than {MAX_BYTES // 2**20}MB.")
                        if time.monotonic() > deadline:
                            raise FetchFailed("The download took too long.")
                    return Fetched(data=bytes(buf), final_url=current, content_type=ctype,
                                   filename=_filename(h.get("content-disposition", "")),
                                   redirects=redirects, truncated=truncated)
            except (FetchBlocked, FetchFailed):
                raise
            except httpcore.ConnectError as e:
                cause = e.__context__ or e.__cause__
                if isinstance(cause, FetchBlocked):
                    raise cause from None
                if "CERTIFICATE" in str(e).upper():
                    raise FetchBlocked("The website's security certificate is not valid. This can mean "
                                       "someone is intercepting the connection, so it wasn't opened.") from e
                raise FetchFailed("Could not connect to the website.") from e
            except httpcore.TimeoutException as e:
                raise FetchFailed("The website took too long to respond.") from e
            except httpcore.ProtocolError as e:
                raise FetchFailed("The website sent an invalid response.") from e
            except httpcore.NetworkError as e:
                raise FetchFailed("The connection to the website failed.") from e
        raise FetchBlocked(f"The link redirects more than {MAX_REDIRECTS} times, which is a common way "
                           "to hide where it really goes.")


def _status_message(status: int) -> str:
    if status in (401, 403):
        return "The file is private: the website wants you to sign in or have permission."
    if status in (404, 410):
        return "The file is not there any more. The link may have expired or been removed."
    if status == 429:
        return "The website is limiting downloads right now. Try again later."
    if status >= 500:
        return "The website had an error. Try again later."
    return f"The website refused the download (code {status})."
