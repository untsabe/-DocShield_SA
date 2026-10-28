"""Scan a document that arrives as a download link instead of an attachment.

Stage 1 (check_link) never contacts the link's website: it runs the offline phishing
checks and, when configured, threat-intelligence lookups on the address itself.

Stage 2 (scan_link) is only run when the user asks. The server downloads the link
through safe_fetch (SSRF-protected, in memory, never opened or executed) and then:
- a document (PDF, Word, photo) gets the full document scan
- a sign-in page on a site that isn't the real provider is reported as phishing
- a program or archive download is reported, not unpacked
"""
from __future__ import annotations

import html as html_lib
import re
from urllib.parse import urljoin, urlsplit

from . import analysis, forensics, links, safe_fetch, scoring
from .models import (
    DocumentType, Finding, LinkCheck, LinkCheckResult, LinkScanResult, LinkSource,
)

PASTED = "Pasted link"

# Real sign-in pages of the file-sharing services people use to send documents.
OFFICIAL_SIGN_IN = {
    "accounts.google.com", "login.microsoftonline.com", "login.live.com", "login.microsoft.com",
    "www.dropbox.com", "account.docusign.com", "auth.services.adobe.com", "wetransfer.com",
}
# Brands that fake "view your document" pages usually imitate -> their real domains.
PAGE_BRANDS: dict[str, tuple[str, ...]] = {
    **{v[0]: tuple(v[1]) for v in links.BRANDS.values()},
    "Office 365": ("microsoft.com", "office.com", "microsoftonline.com", "live.com", "sharepoint.com"),
    "OneDrive": ("live.com", "microsoft.com", "sharepoint.com", "onedrive.com"),
    "SharePoint": ("sharepoint.com", "microsoft.com"),
    "Outlook": ("outlook.com", "live.com", "microsoft.com", "office.com"),
    "Google": ("google.com", "google.co.za"),
    "Dropbox": ("dropbox.com",),
    "Adobe": ("adobe.com",),
    "WeTransfer": ("wetransfer.com", "we.tl"),
}
PASSWORD_RE = re.compile(r"<input\b[^>]*\btype\s*=\s*[\"']?password", re.I)
TITLE_RE = re.compile(r"<title[^>]*>(.{0,300}?)</title>", re.I | re.S)
META_REFRESH_RE = re.compile(
    r"<meta[^>]+http-equiv\s*=\s*[\"']?refresh[^>]*content\s*=\s*[\"'][^\"']*url\s*=\s*([^\"'>\s]+)", re.I)

ARCHIVE_MAGIC = {b"Rar!": "RAR", b"7z\xbc\xaf": "7-Zip", b"\x1f\x8b": "GZip", b"MSCF": "CAB"}
OLE_MAGIC = b"\xd0\xcf\x11\xe0"  # old Office (.doc/.xls) and .msi files
LNK_MAGIC = b"L\x00\x00\x00\x01\x14\x02\x00"


class LinkRejected(ValueError):
    """The pasted text isn't a usable web address."""


# ------------------------------------------------------------------ helpers


def normalise(url: str) -> str:
    url = url.strip()
    if not url:
        raise LinkRejected("Paste a link to check.")
    if any(c in url for c in "\r\n\t ") or len(url) > 2048:
        raise LinkRejected("Paste just one link, without spaces.")
    if not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):
        url = "https://" + url  # people often paste "drive.google.com/..." without https://
    return url


def _registrable(url: str) -> str:
    return links.registrable((urlsplit(url).hostname or "").lower())


def _defang(url: str) -> str:
    host = urlsplit(url).hostname or url
    return host.replace(".", "[.]")


def _headline(verdict: str, outcome: str | None = None) -> str:
    if outcome == "login_page":
        return "Fake sign-in page"
    if outcome == "program":
        return "Link downloads a program"
    return {"GREEN": "No red flags found", "AMBER": "Needs care", "RED": "Dangerous link"}[verdict]


def _summary(verdict: str, findings: list[Finding]) -> str:
    worst = next((f for f in findings if f.status == "fail"), None) or \
        next((f for f in findings if f.status == "warn"), None)
    if worst:
        return f"{worst.title}. {worst.detail}"
    return scoring.summary(verdict, findings)


# ------------------------------------------------------------------ stage 1


def check_link(url: str) -> LinkCheckResult:
    url = normalise(url)
    checks, findings, _ = analysis.scan_links([links.RawLink(url=url, location=PASTED)])
    if not checks:
        raise LinkRejected("That doesn't look like a web address.")
    link = checks[0]
    _, service = safe_fetch.direct_download(url)
    if service:
        findings.append(Finding(
            id="link_file_share", title=f"Shared through {service}", status="info", category="security",
            detail=f"{service} is a real service, but criminals also use it because its links look "
                   "trustworthy. What matters is the file and who sent it."))

    can_fetch, note = True, ("Your computer won't open the link. If you continue, our server downloads it into "
                             "memory, never opens or runs it, and scans what it finds.")
    if link.risk == "dangerous":
        can_fetch, note = False, ("This link is already dangerous, so it won't be opened at all, not even on "
                                  "our server. Delete the message it came in.")
    else:
        try:
            safe_fetch.check_url(url)
        except safe_fetch.FetchBlocked as e:
            can_fetch, note = False, f"{e} Don't open it yourself either."
            findings.append(Finding(id="link_not_fetchable", title="Link can't be opened safely",
                                    status="warn", category="security", points=25, detail=str(e)))
    if can_fetch and link.risk == "suspicious":
        note = ("The link has warning signs. You can still let our server download it - your computer never "
                "opens it - but be very careful with the sender.")

    verdict, _ = scoring.score(findings)
    return LinkCheckResult(url=url, verdict=verdict, headline=_headline(verdict), findings=findings,
                           summary=_summary(verdict, findings) if verdict != "GREEN" else
                           "The address itself shows no phishing tricks and is not on a blocklist. "
                           "That doesn't make the file safe: scan the document to see what's inside.",
                           link=link, can_fetch=can_fetch, fetch_note=note, service=service)


# ------------------------------------------------------------------ stage 2


def _result(outcome: str, findings: list[Finding], link_checks: list[LinkCheck], steps: list[str],
            source: LinkSource | None = None) -> LinkScanResult:
    verdict, _ = scoring.score(findings)
    order = {"fail": 0, "warn": 1, "pass": 2, "info": 3}
    findings.sort(key=lambda f: (order[f.status], -f.points))
    return LinkScanResult(outcome=outcome, verdict=verdict, headline=_headline(verdict, outcome),
                          summary=_summary(verdict, findings), findings=findings, links=link_checks,
                          steps=steps, source=source)


def _chain(url: str, fetch_url: str, fetched: safe_fetch.Fetched | None) -> list[links.RawLink]:
    raw = [links.RawLink(url=url, location=PASTED)]
    if fetch_url != url:
        raw.append(links.RawLink(url=fetch_url, location="Direct download address"))
    for i, r in enumerate(fetched.redirects if fetched else [], 1):
        raw.append(links.RawLink(url=r, location=f"Redirect {i}"))
    return raw


def _kind_of_file(data: bytes, names: list[str]) -> tuple[str, str] | None:
    """('program'|'archive'|'legacy', label) for downloads that aren't scannable documents."""
    exts = {n.rsplit(".", 1)[-1].lower() for n in names if n and "." in n.rsplit("/", 1)[-1]}
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF" or data[:8] == LNK_MAGIC:
        return "program", "a Windows or Linux program"
    bad = exts & set(links.PROGRAM_EXT)
    if bad:
        return "program", f"a .{sorted(bad)[0]} file that can run code"
    for magic, label in ARCHIVE_MAGIC.items():
        if data.startswith(magic):
            return "archive", f"a {label} archive"
    if data[:4] == b"PK\x03\x04" and b"word/document.xml" not in data[:200_000] \
            and b"[Content_Types].xml" not in data[:200_000]:
        return "archive", "a ZIP archive"
    if data[:4] == OLE_MAGIC:
        return "legacy", "an old-style Office or installer file (.doc, .xls or .msi)"
    return None


def _page_outcome(url: str, fetched: safe_fetch.Fetched, service: str | None,
                  findings: list[Finding], raw: list[links.RawLink]) -> tuple[str, list[str]]:
    page = fetched.data.decode("utf-8", "replace")
    host = (urlsplit(fetched.final_url).hostname or "").lower()
    reg = links.registrable(host)
    m = TITLE_RE.search(page)
    title = re.sub(r"\s+", " ", html_lib.unescape(m.group(1))).strip()[:120] if m else ""
    visible = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.I | re.S))
    sample = f"{title} {visible[:20000]}"
    pretends = [b for b, domains in PAGE_BRANDS.items()
                if re.search(rf"\b{re.escape(b)}\b", sample, re.I)
                and not any(reg == d or reg.endswith("." + d) for d in domains)]
    has_password = bool(PASSWORD_RE.search(page))
    refresh = META_REFRESH_RE.search(page)
    if refresh:
        raw.append(links.RawLink(url=urljoin(fetched.final_url, html_lib.unescape(refresh.group(1))),
                                 location="Page forwards to"))

    if host in OFFICIAL_SIGN_IN or (has_password and links.brand_of_official(reg)):
        findings.append(Finding(
            id="link_private_file", title="The file needs you to sign in", status="warn", category="security",
            points=25,
            detail=f"The link leads to the real sign-in page of {host}, so the file is private. Our server never "
                   "signs in to anything."))
        return "sign_in_required", [
            "Only continue if you were expecting this file from someone you know.",
            f"Open {service or 'the service'} yourself by typing its address, not through the link, then sign in "
            "and download the file.",
            "Upload the downloaded file here to scan it before opening it.",
        ]
    if has_password:
        pretend = f", and it pretends to be {pretends[0]}" if pretends else ""
        findings.append(Finding(
            id="link_login_page", title="Link opens a page asking for your password", status="fail",
            category="security", points=80, critical=True,
            detail=f"Instead of a document, the link opens a sign-in form on {_defang(fetched.final_url)}"
                   f"{pretend}. This is how most account-theft (phishing) emails work: the 'document' is bait."))
        return "login_page", [
            "Don't enter any password or details on that page.",
            "If you already typed a password there, change it now on the real website and turn on two-step "
            "verification.",
            "Report the email as phishing and delete it.",
        ]
    if pretends:
        findings.append(Finding(
            id="link_brand_page", title=f"Page claims to be {pretends[0]}", status="fail", category="security",
            points=45,
            detail=f"The page mentions {pretends[0]} but is not on any {pretends[0]} website "
                   f"({_defang(fetched.final_url)}). Fake 'view document' pages copy well-known brands."))
    findings.append(Finding(
        id="link_web_page", title="Link opens a web page, not a file", status="warn", category="security",
        points=25,
        detail=(f"{service} pages need a web browser to download, so the file couldn't be fetched directly. "
                if service == "WeTransfer" else "")
               + "Many fraud emails use a page with a 'View document' button that leads to a fake sign-in."))
    return "web_page", [
        "Don't click buttons on that page or enter any details.",
        "Ask the sender, on a number you already have, to email the document as an attachment.",
        "Scan the attachment here before opening it.",
    ]


def scan_link(url: str, doc_type: DocumentType | None) -> LinkScanResult:
    """Download the link on the server and scan whatever it gives back.

    Raises classify.NeedsDocumentType like a normal scan when the type can't be detected.
    """
    stage1 = check_link(url)
    url = stage1.url
    findings = [f for f in stage1.findings if f.id != "link_ok"]
    if not stage1.can_fetch:
        if stage1.link.risk == "dangerous":
            steps = ["Don't open the link.", "Report the message as phishing and delete it."]
        else:
            steps = ["Don't open the link yourself.",
                     "Ask the sender to email the document as an attachment instead, then scan it here."]
        return _result("blocked", findings, [stage1.link], steps)

    fetch_url, service = safe_fetch.direct_download(url)
    fetched: safe_fetch.Fetched | None = None
    try:
        try:
            fetched = safe_fetch.fetch(fetch_url)
        except safe_fetch.FetchFailed as e:
            if fetch_url == url or e.status is None:
                raise
            fetch_url = url  # the converted download address didn't work; try the link as given
            fetched = safe_fetch.fetch(url)
    except safe_fetch.FetchBlocked as e:
        findings.append(Finding(id="link_fetch_blocked", title="Download stopped for safety", status="fail",
                                category="security", points=60, detail=str(e)))
        checks, more, _ = analysis.scan_links(_chain(url, fetch_url, fetched))
        return _result("blocked", findings + [f for f in more if f.id != "link_ok"], checks,
                       ["Don't open the link.", "Report the message as phishing and delete it."])
    except safe_fetch.FetchFailed as e:
        findings.append(Finding(id="link_unavailable", title="The file couldn't be downloaded",
                                status="warn", category="security", points=20, detail=str(e)))
        checks, more, _ = analysis.scan_links(_chain(url, fetch_url, None))
        return _result("unavailable", findings + [f for f in more if f.id != "link_ok"], checks, [
            "If the file is private, download it yourself only if you trust the sender, then upload it here.",
            "If you weren't expecting it, ask the sender on a number you already have.",
        ])

    raw = _chain(url, fetch_url, fetched)
    source = LinkSource(url=url, final_url=fetched.final_url, redirects=fetched.redirects, service=service,
                        content_type=fetched.content_type or None, filename=fetched.filename,
                        size=len(fetched.data))
    if not fetched.data:
        findings.append(Finding(id="link_empty", title="The link gave back an empty file", status="warn",
                                category="security", points=20, detail="There was nothing to scan."))
        checks, more, _ = analysis.scan_links(raw)
        return _result("unavailable", findings + more, checks, ["Ask the sender to resend the document."], source)

    if fetched.content_type in ("text/html", "application/xhtml+xml") or \
            fetched.data[:200].lstrip().lower().startswith((b"<!doctype html", b"<html")):
        outcome, steps = _page_outcome(url, fetched, service, findings, raw)
        checks, more, _ = analysis.scan_links(raw)
        return _result(outcome, findings + [f for f in more if f.id != "link_ok"], checks, steps, source)

    path_name = urlsplit(fetched.final_url).path.rsplit("/", 1)[-1]
    kind = _kind_of_file(fetched.data, [fetched.filename or "", path_name])
    if kind:
        what, label = kind
        if what == "program":
            findings.append(Finding(
                id="link_program", title="Link downloads a program", status="fail", category="security",
                points=80, critical=True,
                detail=f"The 'document' is really {label}. Invoices and letters are never programs. "
                       "It was not opened or run."))
            steps = ["Don't download or open this file.", "Report the message as phishing and delete it."]
        elif what == "archive":
            findings.append(Finding(
                id="link_archive", title="Link downloads a compressed archive", status="fail", category="security",
                points=50,
                detail=f"The link gives {label} instead of a document. Archives are a common way to slip "
                       "malware past email filters, so it was not unpacked."))
            steps = ["Don't open the archive.", "Ask the sender to send the document itself as a PDF."]
        else:
            findings.append(Finding(
                id="link_legacy_office", title="Old-style Office or installer file", status="warn",
                category="security", points=40,
                detail=f"The link gives {label}. These can contain macros and can't be checked here."))
            steps = ["Don't enable macros or 'editing' if you open it.", "Ask the sender for a PDF instead."]
        checks, more, _ = analysis.scan_links(raw)
        return _result("program" if what == "program" else "archive",
                       findings + [f for f in more if f.id != "link_ok"], checks, steps, source)

    try:
        document = analysis.analyse(fetched.data, doc_type, extra_links=raw, link_source=source)
    except forensics.InvalidImage as e:
        findings.append(Finding(id="link_unsupported", title="Not a document we can scan", status="warn",
                                category="security", points=20,
                                detail=f"{e}. The link gave back a {fetched.content_type or 'file'} file."))
        checks, more, _ = analysis.scan_links(raw)
        return _result("unsupported", findings + [f for f in more if f.id != "link_ok"], checks,
                       ["Ask the sender to email the document as a PDF attachment."], source)

    return LinkScanResult(outcome="document", verdict=document.verdict, headline=document.headline,
                          summary=document.summary, findings=document.findings, links=document.links,
                          steps=document.recommendation.steps, source=source, document=document)

