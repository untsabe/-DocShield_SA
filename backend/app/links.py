"""Find every link in a document and check it for phishing tricks.

These checks run offline, so nothing leaves the server:
- lookalike or impersonating domains of SA banks, SARS and payment providers
- link text that shows one address but opens another
- raw IP addresses, look-alike international characters (punycode), "@" tricks
- link shorteners, free website builders, risky top-level domains
- links that download programs, and script/data links
- lookalike domains *within* the document (acme-supplies.co.za vs acmesuppl1es.co.za)

Optional live threat intelligence (threat_intel.py) is added on top.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

MAX_LINKS = 25

# Official domains of brands that phishing invoices and letters most often imitate.
BRANDS: dict[str, tuple[str, list[str], list[str]]] = {
    # key: (display name, official registrable domains, keywords that suggest the brand)
    "absa": ("Absa", ["absa.co.za", "absa.africa"], ["absa"]),
    "capitec": ("Capitec", ["capitecbank.co.za"], ["capitec", "capitecbank"]),
    "fnb": ("FNB", ["fnb.co.za", "firstrand.co.za"], ["fnb", "firstnationalbank"]),
    "nedbank": ("Nedbank", ["nedbank.co.za"], ["nedbank"]),
    "standardbank": ("Standard Bank", ["standardbank.co.za", "standardbank.com"], ["standardbank", "stanbic"]),
    "investec": ("Investec", ["investec.com", "investec.co.za"], ["investec"]),
    "tymebank": ("TymeBank", ["tymebank.co.za"], ["tymebank"]),
    "discoverybank": ("Discovery Bank", ["discovery.co.za"], ["discoverybank"]),
    "africanbank": ("African Bank", ["africanbank.co.za"], ["africanbank"]),
    "sars": ("SARS", ["sars.gov.za"], ["sars", "sarsefiling", "efiling"]),
    "payfast": ("PayFast", ["payfast.co.za", "payfast.io"], ["payfast"]),
    "yoco": ("Yoco", ["yoco.com", "yoco.co.za"], ["yoco"]),
    "ozow": ("Ozow", ["ozow.com"], ["ozow"]),
    "docusign": ("DocuSign", ["docusign.com", "docusign.net"], ["docusign"]),
    "microsoft": ("Microsoft", ["microsoft.com", "office.com", "microsoftonline.com", "live.com",
                                "outlook.com", "sharepoint.com", "office365.com"],
                  ["microsoft", "office365", "microsoftonline", "sharepoint", "onedrive"]),
}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "rebrand.ly",
              "shorturl.at", "tiny.cc", "rb.gy", "t.ly", "s.id", "buff.ly", "bl.ink", "short.io"}
FREE_HOSTS = {"web.app", "firebaseapp.com", "000webhostapp.com", "weebly.com", "wixsite.com",
              "ngrok.io", "ngrok-free.app", "duckdns.org", "pages.dev", "workers.dev", "glitch.me",
              "blogspot.com", "netlify.app", "vercel.app", "herokuapp.com", "godaddysites.com",
              "sites.google.com", "forms.gle", "r2.dev", "ipfs.io", "trycloudflare.com"}
RISKY_TLDS = {"zip", "mov", "top", "xyz", "click", "country", "gq", "tk", "ml", "cf", "ga", "icu",
              "rest", "cam", "support", "work", "loan", "men", "kim", "buzz", "monster", "cyou"}
FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.za", "outlook.com", "hotmail.com",
             "live.com", "icloud.com", "aol.com", "proton.me", "protonmail.com", "gmx.com",
             "webmail.co.za", "mail.com", "zoho.com", "yandex.com"}
PROGRAM_EXT = {"exe", "scr", "js", "jse", "vbs", "vbe", "bat", "cmd", "msi", "iso", "img", "jar",
               "apk", "docm", "xlsm", "pptm", "hta", "lnk", "ps1", "wsf", "dll", "cpl", "msix"}
ARCHIVE_EXT = {"zip", "rar", "7z", "gz", "tar", "cab"}
LOGIN_WORDS = re.compile(r"log[-_]?in|sign[-_]?in|verify|secure|account|update|banking|payment|"
                         r"password|auth|wallet|confirm", re.I)
MULTI_PART_SUFFIXES = {"co.za", "gov.za", "org.za", "ac.za", "net.za", "web.za", "nom.za", "co.uk",
                       "org.uk", "ac.uk", "gov.uk", "com.au", "co.nz", "com.br", "co.in", "co.ke",
                       "com.ng", "co.zw", "co.bw", "com.na"}

_BARE_TLDS = (r"co\.za|org\.za|gov\.za|ac\.za|net\.za|com|net|org|za|io|info|biz|xyz|top|click|"
              r"online|site|link|live|app|shop|store|icu|ru|cn|tk|ml|ga|cf|gq|africa")
URL_RE = re.compile(
    r"(?<![\w@./-])(?:(?:https?|ftp)://[^\s<>\"'()\[\]]+"
    r"|www\.[^\s<>\"'()\[\]]+"
    rf"|(?:[a-z0-9](?:[a-z0-9-]{{0,61}}[a-z0-9])?\.)+(?:{_BARE_TLDS})\b(?:/[^\s<>\"'()\[\]]*)?)",
    re.I,
)
EMAIL_RE = re.compile(r"\b[a-z0-9._%+-]{1,64}@((?:[a-z0-9-]{1,63}\.)+[a-z]{2,24})\b", re.I)
TRAILING = ".,;:!?'\")]}>"


@dataclass
class RawLink:
    url: str
    text: str | None = None  # the words a reader sees (link annotations / hyperlinks)
    location: str = "Document text"
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    hidden: bool = False


@dataclass
class LinkAssessment:
    url: str
    domain: str
    shown_text: str | None
    location: str
    page: int | None
    bbox: tuple[float, float, float, float] | None
    risk: str  # "low" | "suspicious" | "dangerous"
    reasons: list[str] = field(default_factory=list)
    official_of: str | None = None  # brand name when this is the brand's real website


# ------------------------------------------------------------------ helpers


def registrable(host: str) -> str:
    labels = [l for l in host.lower().strip(".").split(".") if l]
    if len(labels) >= 3 and ".".join(labels[-2:]) in MULTI_PART_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _name_part(reg: str) -> str:
    return reg.split(".")[0]


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# Characters people (and OCR) confuse; used to catch capltec / nedbαnk style lookalikes.
_CONFUSABLE = str.maketrans({"0": "o", "1": "l", "i": "l", "3": "e", "5": "s", "@": "a", "$": "s",
                             "|": "l", "!": "l", "7": "t"})


def _skeleton(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("rn", "m").replace("vv", "w")).translate(_CONFUSABLE)


def lookalike(a: str, b: str) -> bool:
    """True when two different domain names are easy to mistake for each other."""
    na, nb = _name_part(a), _name_part(b)
    if a == b or min(len(na), len(nb)) < 5:
        return False
    if _skeleton(na) == _skeleton(nb):
        return True
    return edit_distance(na, nb) <= (1 if min(len(na), len(nb)) < 8 else 2)


def normalise_url(url: str) -> str:
    url = url.strip().strip(TRAILING)
    if not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):
        url = "http://" + url
    return url


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().strip(".")
    except ValueError:
        return ""


def find_in_text(text: str, location: str = "Document text", hidden: bool = False) -> list[RawLink]:
    out: list[RawLink] = []
    for m in URL_RE.finditer(text):
        start = m.start()
        if start > 0 and text[start - 1] in "@.-/":
            continue  # part of an email address or a longer token
        raw = m.group(0).rstrip(TRAILING)
        if len(raw) < 5 or "." not in raw:
            continue
        out.append(RawLink(url=raw, location=location, hidden=hidden))
    return out


def find_email_domains(text: str) -> list[str]:
    return list(dict.fromkeys(m.group(1).lower() for m in EMAIL_RE.finditer(text)))


# ------------------------------------------------------------------ brand checks


def brand_of_official(reg: str) -> str | None:
    for name, official, _ in BRANDS.values():
        if reg in official:
            return name
    return None


def impersonated_brand(host: str) -> tuple[str, str] | None:
    """(brand, how) if the host borrows a brand's name or looks like its domain but isn't it."""
    reg = registrable(host)
    if brand_of_official(reg):
        return None
    tokens = set(re.split(r"[.\-_]", host))
    squashed = re.sub(r"[.\-_]", "", host)
    for name, official, keywords in BRANDS.values():
        for kw in keywords:
            if kw in tokens or (len(kw) >= 6 and kw in squashed):
                if any(o in host for o in official):
                    return name, f"puts {name}'s real address at the start to look genuine"
                return name, f"uses the name '{name}' but is not {name}'s website"
        for o in official:
            if lookalike(reg, o):
                return name, f"looks like {o} but is a different website"
    return None


# ------------------------------------------------------------------ assessment


def assess(link: RawLink) -> LinkAssessment:
    url = normalise_url(link.url)
    reasons_d: list[str] = []  # dangerous
    reasons_s: list[str] = []  # suspicious
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower().strip(".")
        netloc, path = parts.netloc, parts.path or ""
    except ValueError:
        return LinkAssessment(link.url, "", link.text, link.location, link.page, link.bbox,
                              "suspicious", ["the address is malformed"])

    if scheme in ("javascript", "data", "file", "vbscript"):
        reasons_d.append(f"a '{scheme}:' link that can run code or open files on your computer")
    official = None
    if host:
        reg = registrable(host)
        official = brand_of_official(reg)
        is_ip = False
        try:
            ipaddress.ip_address(host)
            is_ip = True
        except ValueError:
            is_ip = host.isdigit()
        if is_ip:
            reasons_s.append("points to a raw IP address instead of a website name")
        if "xn--" in host or any(ord(c) > 127 for c in host):
            reasons_d.append("uses look-alike international characters (punycode) in the address")
        if "@" in netloc:
            reasons_d.append("hides the real destination after an '@' sign")
        imp = impersonated_brand(host)
        if imp:
            reasons_d.append(imp[1])
        if reg in SHORTENERS or host in SHORTENERS:
            reasons_s.append("a shortened link that hides the real destination")
        if any(host == f or host.endswith("." + f) for f in FREE_HOSTS):
            reasons_s.append("hosted on a free website builder, which phishing pages often use")
        tld = host.rsplit(".", 1)[-1]
        if tld in RISKY_TLDS:
            reasons_s.append(f"uses the '.{tld}' ending, which is common in scams")
        if host.count(".") >= 4 and not is_ip:
            reasons_s.append("has an unusually long chain of sub-domains")
        if scheme == "http" and LOGIN_WORDS.search(host + path) and not official:
            reasons_s.append("an unencrypted (http) page asking for logins or payments")
        ext = path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
        if ext in PROGRAM_EXT:
            reasons_d.append(f"downloads a program or macro file (.{ext})")
        elif ext in ARCHIVE_EXT:
            reasons_s.append(f"downloads a compressed .{ext} file, often used to hide malware")

        shown = (link.text or "").strip()
        if shown:
            m = URL_RE.search(shown)
            shown_host = host_of(normalise_url(m.group(0))) if m else ""
            if shown_host and registrable(shown_host) != reg:
                reasons_d.append(f"the link text shows '{shown_host}' but it really opens '{host}'")
    else:
        reg = ""
        if scheme not in ("javascript", "data", "file", "vbscript", "mailto", "tel"):
            reasons_s.append("the address has no website name")

    if link.hidden:
        reasons_s.append("appears only in text hidden from the reader")

    risk = "dangerous" if reasons_d else "suspicious" if reasons_s else "low"
    return LinkAssessment(
        url=link.url[:500], domain=host or scheme, shown_text=(link.text or None),
        location=link.location, page=link.page, bbox=link.bbox, risk=risk,
        reasons=reasons_d + reasons_s, official_of=official,
    )


def dedupe(links: list[RawLink]) -> list[RawLink]:
    """One entry per address; keep the richest version (with link text or a position).

    An address that only appears as the visible text of a real link is dropped:
    the real link (and any mismatch) is what matters.
    """
    shown = " ".join((l.text or "").lower() for l in links)
    best: dict[str, RawLink] = {}
    for l in links:
        if not l.text and l.url.lower() in shown and not l.hidden:
            continue
        key = normalise_url(l.url).lower().rstrip("/")
        cur = best.get(key)
        if cur is None:
            best[key] = l
        elif (l.text and not cur.text) or (l.bbox and not cur.bbox):
            best[key] = RawLink(url=cur.url, text=l.text or cur.text, location=l.location,
                                page=l.page or cur.page, bbox=l.bbox or cur.bbox,
                                hidden=cur.hidden and l.hidden)
    return list(best.values())[:MAX_LINKS]


def lookalike_pairs(domains: list[str]) -> list[tuple[str, str]]:
    """Pairs of different domains in one document that look almost identical."""
    regs = list(dict.fromkeys(registrable(d) for d in domains if d and "." in d))
    pairs = []
    for i, a in enumerate(regs):
        for b in regs[i + 1:]:
            if lookalike(a, b) and not (brand_of_official(a) and brand_of_official(b)):
                pairs.append((a, b))
    return pairs
