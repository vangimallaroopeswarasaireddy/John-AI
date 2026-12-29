# Safe local setup script for john Desktop AI
Set-Location $PSScriptRoot\..
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Created .env from .env.example"
}
python -m pip install -r requirements.txt
Write-Host "Backend setup complete. Run .\scripts\start.ps1 to start the API on 127.0.0.1:8100."
