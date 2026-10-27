# Starts the DocShield SA API on http://127.0.0.1:8000
# Settings (including ANTHROPIC_API_KEY for AI explanations) are read from backend\.env
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path ".venv")) {
    py -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
}
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created backend\.env - add your ANTHROPIC_API_KEY there to enable AI explanations." -ForegroundColor Yellow
}
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
