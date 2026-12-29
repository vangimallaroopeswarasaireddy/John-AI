# JOHN AI — Development Roadmap

| Phase / Milestone | Scope | Status |
|---|---|---|
| Phase 0 | Monorepo, docs, architecture, CI | Completed |
| Phase 1 | FastAPI backend, SQLAlchemy (SQLite/MySQL 8+), Argon2id auth, 15m JWTs, refresh rotation, Google OAuth RS256 | Completed & Verified |
| Phase 2 | AI orchestrator, Gemini/OpenAI/OpenRouter adapters, SSE streaming, offline diagnostics | Completed & Verified |
| Phase 3 | Futuristic Windows Desktop HUD (React + TypeScript + Vite + Tauri 2 config) | Completed (Vite built; `.exe` needs Rust) |
| Phase 4 | Push-to-talk STT, TTS voice selection, interrupt/stop | Completed (browser/Expo engines active) |
| Phase 5 | User-approved persistent memory, secret blocking, search, export | Completed & Verified |
| Phase 6 | Permission-gated tool registry, Emergency Stop, audit log, allowlisted Windows Agent v0.2.0 | Completed & Verified |
| Milestone A | Apache-2.0 LICENSE, README/AI.md sync, CONTRIBUTING.md, CHANGELOG.md, 15m JWT TTL, Alembic initial migration (`0001_initial_schema.py`) | Completed |
| Milestone B | Unified 10 AI Modes + Telugu/English/code-mixed/Roman-Telugu intelligence + `argon2-cffi` + `psutil` | Completed & Verified |
| Milestone C | Unified 12-Agent Coordinator (incl. `DataAnalysisAgent`, cycle/depth/dedup/timeout guards) + Desktop **Agents** tab | Completed & Verified |
| Milestone D | In-memory Vision & document upload (`POST /api/v1/vision/analyze`, PNG/JPG/WEBP/TXT/MD/CSV/JSON, optional OCR & Gemini Vision) | Completed & Verified |
| Milestone E | Unified Android Companion (`apps/android`, Expo SDK 52, Google Sign-In, SecureStore, 10 Modes, 12 Agents, image upload, `tsc --noEmit`) | Implemented & Typechecked |
| Packaging & Release | Native Tauri 2 `.exe`/`.msi` build (needs Rust), Android device/emulator launch, MySQL migration run, SecurityAgent ML upgrade | Pending |
