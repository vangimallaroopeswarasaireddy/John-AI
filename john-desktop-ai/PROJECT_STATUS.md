# PROJECT_STATUS.md — john Desktop AI

**Version:** 0.1.0  
**Current Phase:** Phase 10 — Release Readiness & Documentation (All 10 Phases Complete)  
**Target Platform:** Windows 10 22H2+ / Windows 11  
**Primary Runtime:** Python 3.12 + FastAPI + Ollama (local-first)  

## Detected Hardware & Environment
- **GPU:** `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (6144 MiB total VRAM, ~6001 MiB free at inspection)
- **Python:** 3.12.10
- **Node / npm:** v20.20.2 / 10.8.2
- **Ollama CLI:** Not detected on `PATH` (install from https://ollama.com/download/windows to enable local `gemma3:4b` and `qwen3:4b` inference)

## Implementation Checklist

| Phase | Milestone | Status | Notes |
|---|---|---|---|
| **Phase 1** | Project foundation, FastAPI, config, Ollama client, health checks | **Completed** | Strictly bound to `127.0.0.1`; existing `john-ai` workspace untouched |
| Phase 2 | Local AI (Gemma 3 4B vision + Qwen 3 4B reasoning + Model Manager) | **Completed** | Sequential VRAM unloading, `TaskPlan` SHA-256 hashing, vision perception, unit tests passing |
| Phase 3 | Computer vision (MSS capture, Pillow/OpenCV preprocessing, OCR) | **Completed** | Monitor validation, on-demand JPEG capture, OCR adapter, and unit tests passing |
| Phase 4 | Windows automation (mouse, keyboard, UI Automation, app allowlist) | **Completed** | Allow-listed launcher (`shell=False`), boundary-checked mouse, safe key/shortcut allowlists, mocked tests passing |
| Phase 5 | Security (policy engine, short-lived hash-bound approvals, emergency stop) | **Completed** | Policy allowlist, SHA-256 hash-bound single-use tokens, emergency stop, secret-redacting audit log passing tests |
| Phase 6 | Autonomous execution loop (plan, approve, execute, observe, verify) | **Completed** | Executor, OCR verifier, TaskManager, hash-bound execution & mocked acceptance test passing |
| Phase 7 | Local voice (faster-whisper STT, Piper TTS, VAD, wake word) | **Completed** | Honest capability detection, consent-off default, mute/interrupt controls, and unit tests passing |
| Phase 8 | Electron + React + TypeScript desktop UI | **Completed** | Electron main/preload (`contextIsolation`, `sandbox`), React/Vite dashboard, emergency stop, model manager |
| Phase 9 | SQLite memory & persistence | **Completed** | SQLite schema, parameterized CRUD/search repo, secret-blocking guard, and persistence tests passing |
| Phase 10 | Full testing, security review & documentation | **Completed** | README, AI.md, INSTALLATION.md, setup script, 30/30 pytest & Vite build verified |

## Hardware Optimization Notes (16 GB RAM / 6 GB VRAM)
- Prefer `Q4` quantized models
- Default context window: `4096` tokens (`OLLAMA_CONTEXT_LENGTH=4096`)
- Sequential model loading only (never keep `gemma3:4b` and `qwen3:4b` resident simultaneously on 6 GB VRAM)
- Graceful CPU fallback if GPU acceleration is unavailable
