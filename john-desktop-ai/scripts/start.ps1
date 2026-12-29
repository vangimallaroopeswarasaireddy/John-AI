# Start john Desktop AI backend strictly on 127.0.0.1
Set-Location $PSScriptRoot\..
uvicorn app.main:app --reload --host 127.0.0.1 --port 8100
