# john Desktop AI (v0.1.0)

Local-first Windows computer-use AI desktop assistant powered by **Python + FastAPI + Ollama** (`gemma3:4b` vision, `qwen3:4b` reasoning) and an **Electron + React + TypeScript** interface.

## Detected Target Hardware
- **GPU:** NVIDIA GeForce RTX 3050 6GB Laptop GPU (`6144 MiB` VRAM)
- **RAM Profile:** Optimized for `16 GB` RAM / `6 GB` VRAM (`Q4` quantization, `4096` context length, **sequential model loading only**)

## Quick Start

### 1. Start Backend (`127.0.0.1:8100`)
```powershell
cd john-desktop-ai
.\scripts\start.ps1
```
Open interactive docs at `http://127.0.0.1:8100/docs`.

### 2. Install Ollama & Pull Local Models (Optional for Live Inference)
Install Ollama for Windows from https://ollama.com/download/windows, then run:
```powershell
.\scripts\install_models.ps1
```

### 3. Run Desktop Frontend
```powershell
cd john-desktop-ai\frontend
npm install
npm run dev
```
Build production bundle:
```powershell
npm run build
```

## API Summary (`/api/v1`)
- `GET /health`, `GET /system` — Backend status, Ollama reachability, real GPU/VRAM telemetry
- `GET /models`, `POST /models/select`, `POST /models/unload`, `POST /models/pull` — Sequential VRAM model management
- `POST /chat`, `POST /plan`, `POST /vision/analyze` — Local reasoning, SHA-256 hash-bound task planning, vision perception
- `GET /vision/monitors`, `GET /screen`, `POST /vision/ocr` — On-demand screenshot capture & OCR
- `GET /applications`, `POST /applications/open` — Allow-listed Windows application launcher
- `POST /approvals`, `POST /actions/stop`, `GET /security/status` — Hash-bound single-use approval tokens, global Emergency Stop, secret-redacting audit log
- `POST /tasks`, `GET /tasks`, `GET /tasks/{id}`, `POST /tasks/{id}/cancel`, `POST /actions/execute` — Bounded execution & OCR verification loop
- `GET /voice/status`, `POST /voice/mute`, `POST /voice/interrupt` — Consent-safe local voice status & controls
- `GET /memory`, `POST /memory`, `DELETE /memory/{id}` — Parameterized SQLite memory with secret-blocking guard

## Security Defaults
- Bound strictly to `127.0.0.1`
- `READ_ONLY_MODE=true` by default
- Never executes arbitrary shell commands (`shell=False` strictly enforced)
- Single-use SHA-256 hash-bound approval tokens
- Global Emergency Stop halts all tool execution immediately
- Automatic secret redaction in audit logs and secret rejection in SQLite memory

## Testing
```powershell
cd john-desktop-ai
python -m pytest tests -v
```

See [docs/INSTALLATION.md](docs/INSTALLATION.md) and [PROJECT_STATUS.md](PROJECT_STATUS.md) for full details.
