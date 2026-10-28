# Starts the DocShield SA API on https://127.0.0.1:8443 (TLS 1.2+ only, TLS 1.3 preferred)
# Settings (including ANTHROPIC_API_KEY for AI explanations) are read from backend\.env
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path ".venv")) {
    py -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements-dev.txt --extra-index-url https://download.pytorch.org/whl/cpu
}
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    $secret = .\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"
    (Get-Content ".env") -replace '^DOCSHIELD_SECRET=$', "DOCSHIELD_SECRET=$secret" | Set-Content ".env" -Encoding utf8
    # Only the current user may read the file that holds the API keys.
    icacls ".env" /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
    Write-Host "Created backend\.env with a random DOCSHIELD_SECRET - add your ANTHROPIC_API_KEY there to enable AI explanations." -ForegroundColor Yellow
}
if (-not (Test-Path "certs\localhost.pem")) {
    .\.venv\Scripts\python tools\make_dev_certs.py
}
# Bound to loopback only; HTTPS is required, so plain HTTP requests are refused.
$env:DOCSHIELD_REQUIRE_HTTPS = "1"
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8443 `
    --ssl-certfile certs\localhost.pem --ssl-keyfile certs\localhost-key.pem `
    --no-server-header --no-date-header
