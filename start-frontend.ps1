# Starts the DocShield SA web app on https://localhost:5180
# Browser -> Vite and Vite -> API are both HTTPS, and Vite checks the API's certificate.
Set-Location "$PSScriptRoot\frontend"
if (-not (Test-Path "node_modules")) { npm ci }
if (-not (Test-Path "..\backend\certs\localhost.pem")) {
    Write-Host "No HTTPS certificates yet - run .\start-backend.ps1 first (it creates them)." -ForegroundColor Yellow
    exit 1
}
Write-Host "If the browser warns about the certificate, trust the local dev CA once:" -ForegroundColor Cyan
Write-Host "    certutil -user -addstore Root `"$PSScriptRoot\backend\certs\dev-ca.pem`"" -ForegroundColor Cyan
npm run dev
