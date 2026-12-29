# JOHN AI — 100,000-Case Testing & Evaluation Platform

Independent, reproducible testing & evaluation platform for the JOHN AI ecosystem.

## Quick Reproduce Commands
```powershell
# 1. Build reproducible dataset manifest (SHA-256 verified)
python testing\runners\build_manifest.py

# 2. Generate exactly 100,000 unique traceable test cases (JSONL per category)
python testing\runners\generate_100k_catalog.py

# 3. Execute real evaluation engine & generate HTML/JSON/CSV/Markdown reports
python testing\runners\run_platform.py
```

Open `testing/reports/dashboard.html` in any browser to view the interactive evaluation dashboard.

## Honesty Policy
Generated, executed, passed, failed, skipped, and blocked counts are reported strictly separately. Tests requiring missing hardware (microphone/audio ASR, Android device, external APIs) are recorded as `blocked` — never falsely marked `passed`.
