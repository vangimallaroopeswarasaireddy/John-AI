# JOHN Hybrid Windows 11 AI PC Assistant (Dell G15 5530 Edition)

A modular, local-first + cloud-hybrid personal AI assistant tailored for **Windows 11** on **Dell G15 5530** (`Intel Core i5-13450HX`, `16 GB DDR5`, `NVIDIA GeForce RTX 3050 6 GB GDDR6`).

All modules, prompts, toast notifications, and Task Scheduler jobs use **JOHN** branding (`john-pc/`).

---

## Verified Architecture & Modules

| Phase | File | Purpose |
|---|---|---|
| 1 | `requirements.txt`, `.env.example`, `.gitignore` | Python `3.12.10` `.venv`, RTX 3050 6 GB Ollama tuning vars |
| 2 | `audit_log.py`, `john_core.py` | WAL SQLite `audit.db` logger, human approval gates, local Ollama tool agent (`MAX_STEPS = 6`) |
| 3 | `web_learner.py` | Allow-listed RSS/Atom → `trafilatura` → SHA-256 dedup → `nomic-embed-text` (768d) → atomic SQLite FTS5 + `sqlite-vec` RRF |
| 4 | `auto_updater.py`, `scripts/register_task.ps1` | Scheduled `JohnAutoUpdater` (Sunday 3:00 AM, `pythonw.exe`), digest diff, `[web_learner]` logs, read-only pip audit, non-blocking `win11toast` |
| 5 | `john_hybrid.py` | Unified offline/online router (`openai` SDK, `stream=False`), privacy gate, sticky local tools, mid-loop cloud→local fallback |
| 6 | `voice_io.py` | Offline `openWakeWord` (ONNX), 6 P-core CPU `faster-whisper` (`0 GB` VRAM contention), `kokoro-onnx` `en-gb` TTS, push-to-talk loop |
| 7 | `ui_control.py` | Safe `pywinauto`, `pycaw` (`EndpointVolume`), brightness, `mss`, `pyperclip`, optional `watchdog`, `Ctrl+Alt+Q` panic hotkey |
| 8 | `tests/*.py` | Mocked `pytest` suite covering audit log, hybrid router, privacy gate, RAG isolation, and updater |

---

## Dell G15 5530 RTX 3050 6 GB Ollama Startup

```powershell
$env:OLLAMA_FLASH_ATTENTION="1"
$env:OLLAMA_KV_CACHE_TYPE="q8_0"
$env:OLLAMA_CONTEXT_LENGTH="16384"
$env:OLLAMA_NUM_PARALLEL="1"
$env:OLLAMA_MAX_LOADED_MODELS="1"
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
```

Verified fit: `qwen3.5:4b` runs at **`100% GPU`**, `CONTEXT 16384`, leaving VRAM headroom alongside `nomic-embed-text`.

---

## Common Commands

```powershell
Set-Location c:\VRSR\john-ai\john-pc
.\.venv\Scripts\Activate.ps1

# Hybrid CLI (auto | offline | online)
python john_hybrid.py --status
python john_hybrid.py

# Continual Web RAG
python web_learner.py
python web_learner.py --list-pending
python web_learner.py --approve-all
python web_learner.py --query "ollama release"

# Updater & Toast
python auto_updater.py --test-toast
python auto_updater.py
powershell -ExecutionPolicy Bypass -File .\scripts\register_task.ps1

# Voice (use --device <index> from --test-mic)
python voice_io.py --test-mic
python voice_io.py --test-stt --device 1 --seconds 5
python voice_io.py --wake-word --device 1
python voice_io.py --run-voice

# Safe UI & Hardware Controls
python ui_control.py --list-windows
python ui_control.py --volume
python ui_control.py --brightness
python ui_control.py --screenshot
python ui_control.py --clipboard

# Automated Tests
pytest -v
```

### Optional Kokoro TTS Weights
Download `kokoro-v1.0.onnx` and `voices-v1.0.bin` from [thewh1teagle/kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases) into `models/`.

---

## Security Constraints
- Never commits `.env`, `*.db*`, `update.log`, or `models/`.
- Zero raw `os.system()`, arbitrary PowerShell/CMD execution, or Registry editing exposed to the LLM.
- No unattended `pip install -U` in scheduled tasks.
- Always uses `stream=False` with Gemini's OpenAI-compatible beta endpoint.
- Always keeps unapproved RAG articles (`status='pending'`) isolated from retrieval and tags retrieved text as untrusted reference data.
- Optional `Windows-MCP` must run in Python `3.14+` via `uv`, local `stdio` only, with `--exclude-tools "PowerShell,Registry"`.
