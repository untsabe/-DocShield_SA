# Starts the DocShield SA API on http://127.0.0.1:8000
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path ".venv")) {
    py -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
}
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
