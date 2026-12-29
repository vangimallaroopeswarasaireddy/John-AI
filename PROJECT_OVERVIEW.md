# JOHN AI Ecosystem — Project Overview

All three modules in `c:\VRSR\john-ai` are implemented, tested, and verified.

| Module | Directory | Ports | Purpose | Tests / Build |
|---|---|---|---|---|
| **Main JOHN AI** | `backend/`, `apps/desktop/`, `apps/android/`, `windows-agent/` | API `8000`, HUD `5173`, Agent `8765` | JOHN futuristic desktop HUD, Gemini/OpenAI/OpenRouter chat, auth/JWT/refresh rotation, voice STT/TTS, memory, tasks, Emergency Stop, Android Expo companion | **10/10 pytest** + Vite build OK |
| **john Desktop AI** | `john-desktop-ai/` | API `8100`, UI `5174` | Local-first Ollama computer-use agent (`gemma3:4b` + `qwen3:4b`), sequential 6 GB VRAM loading, MSS/OCR, allowlisted mouse/keyboard/apps, SHA-256 hash-bound approvals, SQLite memory | **30/30 pytest** + Vite build OK |
| **JOHN AI Brain 2.0** | `john-ai-brain/` | API `8200`, UI `5175` | Hybrid local-first + opt-in cloud (Gemini/OpenAI/OpenRouter), **11 real agents**, Telugu/English/Roman-Telugu intelligence, RAG + cosine vector search, opt-in HTTPS Update Manager + scheduler, knowledge gaps, consented deduped QLoRA dataset/model registry, approve/deploy/rollback | **37/37 pytest** + Vite build OK |

## Launch Everything (Windows)
```powershell
cd c:\VRSR\john-ai
.\scripts\start_all.ps1
```
Pass `-IncludeWindowsAgent` to also launch the local telemetry agent (`127.0.0.1:8765`).

## Manual Prerequisites for Optional Features
- **Local Offline LLMs & Embeddings:** Install [Ollama for Windows](https://ollama.com/download/windows), then run `john-desktop-ai\scripts\install_models.ps1`.
- **Cloud Hybrid Mode inside Brain 2.0:** Copy `john-ai-brain\.env.example` to `john-ai-brain\.env` and set `CLOUD_ENABLED=true` (uses `GEMINI_API_KEY` from your environment).
- **Opt-In Internet Knowledge Updates:** Set `INTERNET_UPDATES_ENABLED=true` in `john-ai-brain\.env`.
- **Native Windows Desktop Installers:** Install Rust (`rustup`) for Tauri 2 (`apps/desktop/src-tauri`) or add `electron` as a dev dependency in `john-desktop-ai/frontend` / `john-ai-brain/desktop`.
- **Offline QLoRA Training:** Export an approved Telugu-English JSONL dataset from Brain 2.0 and run `python john-ai-brain\scripts\train_qlora.py --dataset <file.jsonl>`.
