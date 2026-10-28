"""Optional live threat intelligence for links found in a document.

Each provider is switched on by putting its free key in backend/.env:
- GOOGLE_SAFE_BROWSING_KEY  Google Safe Browsing v4 (free, non-commercial use)
- URLHAUS_AUTH_KEY          abuse.ch URLhaus (free)
- VIRUSTOTAL_API_KEY        VirusTotal v3 (free key: 4 lookups a minute, non-commercial use)

Privacy: only the link is sent, never document text. Query strings and
fragments are removed first because they can carry personal data (email
addresses, tokens). VirusTotal is only *looked up*, never submitted to, but the
lookup still reveals the link to VirusTotal, which shares data with its community.
"""
from __future__ import annotations

import base64
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx

TIMEOUT = 5.0
CACHE_SECONDS = 3600
VT_MAX_PER_SCAN = 4  # free key allows 4 requests a minute

_log = logging.getLogger("uvicorn.error")
_cache: dict[tuple[str, str], tuple[float, "IntelHit"]] = {}


@dataclass
class IntelHit:
    provider: str
    verdict: str  # "malicious" | "suspicious" | "clean" | "unknown" | "error"
    detail: str


def _on() -> bool:
    return os.getenv("DOCSHIELD_THREAT_INTEL", "1") != "0"


# Offline stand-in for live demos (DOCSHIELD_THREAT_INTEL_DEMO=1). It never touches the
# network, only "lists" addresses on reserved test domains (RFC 2606: .test, .invalid,
# .example), and every result it gives is labelled as simulated.
DEMO_PROVIDER = "Demo blocklist (SIMULATED)"
DEMO_TLDS = ("test", "invalid", "example")


def demo_on() -> bool:
    return os.getenv("DOCSHIELD_THREAT_INTEL_DEMO", "0") == "1"


def _demo(url: str) -> IntelHit:
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    if host.rsplit(".", 1)[-1] in DEMO_TLDS:
        return IntelHit(DEMO_PROVIDER, "malicious",
                        "on the offline demo blocklist (simulated result, not live threat intelligence)")
    return IntelHit(DEMO_PROVIDER, "unknown", "not on the offline demo blocklist (simulated provider)")


def live_providers() -> list[str]:
    if not _on():
        return []
    out = []
    if os.getenv("GOOGLE_SAFE_BROWSING_KEY"):
        out.append("Google Safe Browsing")
    if os.getenv("URLHAUS_AUTH_KEY"):
        out.append("URLhaus")
    if os.getenv("VIRUSTOTAL_API_KEY"):
        out.append("VirusTotal")
    return out


def providers() -> list[str]:
    return live_providers() + ([DEMO_PROVIDER] if demo_on() else [])


def status() -> str:
    live = live_providers()
    demo = (" DEMO MODE: an offline, simulated blocklist is switched on; its results are not live "
            "threat intelligence.") if demo_on() else ""
    if live:
        return "Live threat intelligence: " + ", ".join(live) + "." + demo
    if demo:
        return "Offline link checks only." + demo
    if not _on():
        return "Live threat intelligence switched off (offline link checks only)"
    return "Offline link checks only (add a free key to backend/.env for live threat intelligence)"


def strip_private(url: str) -> str:
    """Scheme, host and path only."""
    try:
        p = urlsplit(url)
        return urlunsplit((p.scheme or "http", p.netloc.rsplit("@", 1)[-1], p.path or "/", "", ""))
    except ValueError:
        return url


# ------------------------------------------------------------------ providers


def _safe_browsing(urls: list[str]) -> dict[str, IntelHit]:
    key = os.environ["GOOGLE_SAFE_BROWSING_KEY"]
    body = {
        "client": {"clientId": "docshield-sa", "clientVersion": "1.0"},
        "threatInfo": {
            "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE",
                            "POTENTIALLY_HARMFUL_APPLICATION"],
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": u} for u in urls],
        },
    }
    r = httpx.post("https://safebrowsing.googleapis.com/v4/threatMatches:find",
                   params={"key": key}, json=body, timeout=TIMEOUT)
    r.raise_for_status()
    found = {m["threat"]["url"]: m["threatType"] for m in r.json().get("matches", [])}
    labels = {"SOCIAL_ENGINEERING": "phishing", "MALWARE": "malware",
              "UNWANTED_SOFTWARE": "unwanted software", "POTENTIALLY_HARMFUL_APPLICATION": "harmful app"}
    return {u: IntelHit("Google Safe Browsing", "malicious", f"listed for {labels.get(found[u], found[u])}")
            if u in found else IntelHit("Google Safe Browsing", "clean", "not on Google's unsafe list")
            for u in urls}


def _urlhaus(url: str) -> IntelHit:
    r = httpx.post("https://urlhaus-api.abuse.ch/v1/url/", data={"url": url},
                   headers={"Auth-Key": os.environ["URLHAUS_AUTH_KEY"]}, timeout=TIMEOUT)
    r.raise_for_status()
    j = r.json()
    if j.get("query_status") == "ok":
        state = j.get("url_status", "listed")
        return IntelHit("URLhaus", "malicious", f"known malware link ({state})")
    if j.get("query_status") == "no_results":
        return IntelHit("URLhaus", "clean", "not in the URLhaus malware database")
    return IntelHit("URLhaus", "unknown", f"lookup returned '{j.get('query_status')}'")


def _virustotal(url: str) -> IntelHit:
    vid = base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")
    r = httpx.get(f"https://www.virustotal.com/api/v3/urls/{vid}",
                  headers={"x-apikey": os.environ["VIRUSTOTAL_API_KEY"]}, timeout=TIMEOUT)
    if r.status_code == 404:
        return IntelHit("VirusTotal", "unknown", "never scanned by VirusTotal")
    if r.status_code == 429:
        return IntelHit("VirusTotal", "unknown", "free lookup limit reached, try again in a minute")
    r.raise_for_status()
    stats = r.json()["data"]["attributes"].get("last_analysis_stats", {})
    bad, sus = stats.get("malicious", 0), stats.get("suspicious", 0)
    total = sum(stats.values()) or 1
    if bad >= 2:
        return IntelHit("VirusTotal", "malicious", f"{bad} of {total} security vendors flag it")
    if bad or sus >= 2:
        return IntelHit("VirusTotal", "suspicious", f"{bad + sus} of {total} vendors flag it as suspicious")
    return IntelHit("VirusTotal", "clean", f"0 of {total} security vendors flag it")


# ------------------------------------------------------------------ lookup


def _cached(provider: str, url: str) -> IntelHit | None:
    hit = _cache.get((provider, url))
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    return None


def _store(provider: str, url: str, hit: IntelHit) -> None:
    if hit.verdict != "error":
        if len(_cache) > 1000:
            _cache.clear()
        _cache[(provider, url)] = (time.monotonic(), hit)


def check(urls: list[str]) -> dict[str, list[IntelHit]]:
    """Look up each URL with every configured provider. Keys are the original URLs."""
    names = providers()
    results: dict[str, list[IntelHit]] = {u: [] for u in urls}
    if not names or not urls:
        return results
    clean = {u: strip_private(u) for u in urls}

    def run(provider: str, fn, url: str) -> tuple[str, IntelHit]:
        cached = _cached(provider, clean[url])
        if cached:
            return url, cached
        try:
            hit = fn(clean[url])
        except Exception as e:  # network failures must never break a scan
            _log.warning("%s lookup failed: %s", provider, type(e).__name__)
            hit = IntelHit(provider, "error", "lookup failed (network or key problem)")
        _store(provider, clean[url], hit)
        return url, hit

    if DEMO_PROVIDER in names:
        for u in urls:
            results[u].append(_demo(u))
    jobs = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        if "Google Safe Browsing" in names:
            todo = [u for u in urls if not _cached("Google Safe Browsing", clean[u])]
            for u in urls:
                if u not in todo:
                    results[u].append(_cached("Google Safe Browsing", clean[u]))
            if todo:
                def sb():
                    try:
                        by_clean = _safe_browsing(sorted({clean[u] for u in todo}))
                        for u in todo:
                            _store("Google Safe Browsing", clean[u], by_clean[clean[u]])
                        return [(u, by_clean[clean[u]]) for u in todo]
                    except Exception as e:
                        _log.warning("Google Safe Browsing lookup failed: %s", type(e).__name__)
                        return [(u, IntelHit("Google Safe Browsing", "error",
                                             "lookup failed (network or key problem)")) for u in todo]
                jobs.append(pool.submit(sb))
        if "URLhaus" in names:
            jobs += [pool.submit(lambda u=u: [run("URLhaus", _urlhaus, u)]) for u in urls]
        if "VirusTotal" in names:
            jobs += [pool.submit(lambda u=u: [run("VirusTotal", _virustotal, u)])
                     for u in urls[:VT_MAX_PER_SCAN]]
        for job in jobs:
            for url, hit in job.result():
                results[url].append(hit)
    return results
