# JOHN AI — Windows Automation Agent

Local companion service exposing read-only Windows telemetry and an allow-listed application catalog.

## Run

```powershell
$env:WINDOWS_AGENT_TOKEN = "your-shared-secret"
python agent.py
```

The agent listens strictly on `127.0.0.1:8765` and never executes arbitrary shell commands.
