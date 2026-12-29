# Start john AI Brain backend strictly on 127.0.0.1:8200
Set-Location $PSScriptRoot\..\backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8200
