# Starts the DocShield SA web app on http://localhost:5180
Set-Location "$PSScriptRoot\frontend"
if (-not (Test-Path "node_modules")) { npm install }
npm run dev
