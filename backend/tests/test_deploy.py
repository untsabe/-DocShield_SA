"""Production (Render) configuration. Settings are read at import, so each case runs in a fresh process."""
import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

PROBE = r"""
import json
from fastapi.testclient import TestClient
from app.main import app
site = TestClient(app, base_url="https://veriguard.onrender.com")
plain = TestClient(app, base_url="http://10.0.0.7:10000")
out = {}
def grab(name, r):
    out[name] = {"status": r.status_code, "csp": r.headers.get("content-security-policy", ""),
                 "cache": r.headers.get("cache-control", ""), "hsts": r.headers.get("strict-transport-security", ""),
                 "type": r.headers.get("content-type", ""), "body": r.text[:60]}
grab("index", site.get("/"))
grab("deep_link", site.get("/results"))
grab("asset", site.get("/assets/app.js"))
grab("traversal", site.get("/..%2F..%2Fapp%2Fconfig.py"))
grab("api_health", site.get("/api/health"))
grab("api_missing", site.get("/api/nope"))
grab("docs", site.get("/docs"))
grab("probe_http", plain.get("/healthz"))
grab("plain_http", plain.get("/api/health"))
grab("other_host", TestClient(app, base_url="https://evil.example").get("/"))
grab("cross_origin", site.post("/api/link/check", json={"url": "x", "consent": True},
                               headers={"Origin": "https://evil.example"}))
grab("same_origin", site.post("/api/link/check", json={"url": "https://example.com/a.pdf", "consent": False},
                              headers={"Origin": "https://veriguard.onrender.com"}))
print("RESULT" + json.dumps(out))
"""


def run(tmp_path, **env):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    full = {**os.environ, "DOCSHIELD_PROMPT_GUARD": "0", "DOCSHIELD_THREAT_INTEL": "0",
            "DOCSHIELD_FRONTEND_DIST": str(dist), **env}
    full.pop("DOCSHIELD_ALLOWED_HOSTS", None)
    full.pop("DOCSHIELD_ALLOWED_ORIGINS", None)
    p = subprocess.run([sys.executable, "-c", PROBE], cwd=BACKEND, env=full, capture_output=True, text=True,
                       timeout=120)
    return p, (json.loads(p.stdout.split("RESULT", 1)[1]) if "RESULT" in p.stdout else None)


RENDER = {"DOCSHIELD_ENV": "production", "DOCSHIELD_SECRET": "x" * 48,
          "RENDER_EXTERNAL_HOSTNAME": "veriguard.onrender.com"}


def test_render_production(tmp_path):
    p, r = run(tmp_path, **RENDER)
    assert r, p.stderr[-2000:]
    assert r["index"]["status"] == 200 and "root" in r["index"]["body"]
    assert "script-src 'self'" in r["index"]["csp"] and r["index"]["cache"] == "no-cache"
    assert "max-age=63072000" in r["index"]["hsts"]
    assert r["deep_link"]["status"] == 200 and "root" in r["deep_link"]["body"]  # SPA routes
    assert r["asset"]["status"] == 200 and "immutable" in r["asset"]["cache"]
    assert "config" not in r["traversal"]["body"].lower() or r["traversal"]["status"] == 404
    assert r["api_health"]["status"] == 200 and "default-src 'none'" in r["api_health"]["csp"]
    assert r["api_health"]["cache"] == "no-store"
    assert r["api_missing"]["status"] == 404 and "root" not in r["api_missing"]["body"]
    assert r["docs"]["status"] != 200 or "swagger" not in r["docs"]["body"].lower()
    assert r["probe_http"]["status"] == 200 and r["probe_http"]["body"] == "ok"  # Render health check
    assert r["plain_http"]["status"] == 403  # everything else is HTTPS-only
    assert r["other_host"]["status"] == 400
    assert r["cross_origin"]["status"] == 403
    assert r["same_origin"]["status"] == 400  # reached the endpoint (consent missing)


def test_production_refuses_to_start_without_a_host(tmp_path):
    env = {**RENDER, "RENDER_EXTERNAL_HOSTNAME": ""}
    p, r = run(tmp_path, **env)
    assert r is None and "DOCSHIELD_PUBLIC_HOSTS" in p.stderr


def test_custom_domain(tmp_path):
    p, r = run(tmp_path, **RENDER, DOCSHIELD_PUBLIC_HOSTS="veriguard.co.za")
    assert r and r["index"]["status"] == 200
