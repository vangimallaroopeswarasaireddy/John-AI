# JOHN AI

[![JOHN AI CI](https://github.com/vangimallaroopeswarasaireddy/John-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/vangimallaroopeswarasaireddy/John-AI/actions/workflows/ci.yml)
[![JOHN AI Testing Platform](https://github.com/vangimallaroopeswarasaireddy/John-AI/actions/workflows/testing-platform.yml/badge.svg)](https://github.com/vangimallaroopeswarasaireddy/John-AI/actions/workflows/testing-platform.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

### Your Unified Personal AI Assistant & Local PC Agent | Windows 11 + Android

**JOHN AI** is a modular, privacy-first personal AI assistant uniting **Command Chat** (with automatic local PC/Ollama routing), a Slack-style **Agent Chat** multi-agent workspace, an **Intelligence Hub** (**Plan → Verify Loop**, **Knowledge Graph Memory**, **Scheduled Routines**, **SSRF-Safe Web Research**, **MCP Client Hub**, and **GitHub MCP Auto-Learn**), a **Local Dell G15 PC Agent** (Ollama CUDA GPU, offline Whisper + Kokoro voice, `john-pc` bridge), **10 AI Modes**, **Telugu & English intelligence**, a **12-Agent Coordinator**, **Vision & Document Analysis**, and permission-gated Windows automation behind **one unified FastAPI backend (`:8000`)**.

- **License:** Apache-2.0 ([LICENSE](LICENSE))
- **Platforms:** Windows 10/11 (React + TypeScript + Vite + Tailwind + Tauri 2 config) & Android (React Native + Expo SDK 52)
- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, SQLite (dev) / MySQL 8+ (prod)
- **Local AI Runtime:** Ollama `0.33.0` on **CUDA GPU** (`qwen3.5:4b`, `nomic-embed-text:latest`, `q8_0` KV cache, `16K` ctx) + offline `faster-whisper` STT + `Kokoro` ONNX TTS + `openWakeWord`
- **Security & Privacy:** Argon2id password hashing, Google OAuth 2.0 RS256 ID-token verification, 15-min JWT access tokens, single-use refresh-token rotation, `JOHN_STRICT_LOCAL_ONLY` egress kill-switch, prompt-injection screening, SSRF protection, zero external font CDNs, zero analytics SDKs, localhost-only bindings, audit logging, and Emergency Stop

---

## Current Status (Evidence-Based)

| Capability | Status | Location |
|---|---|---|
| Unified FastAPI backend (`:8000`, `27 passed` pytest) | **Verified Live** | `backend/` |
| Local PC Agent bridge (`:8787`, `15 passed` pytest) + WS proxy | **Verified Live** | `john-pc/`, `backend/app/api/pc_agent.py` |
| Ollama CUDA GPU (`:11434`, `RTX 3050 6GB`, `nvidia-smi` + `START GPU`) | **Verified Live** | `john-pc/john_core.py`, `PcAgentView.tsx` |
| Google Sign-In (RS256 JWKS verification, no password forms in HUD) | **Verified Live** | `backend/app/api/auth.py`, `AuthGate.tsx` |
| **Command** chat + automatic PC/Ollama intent routing (REST + SSE) | **Verified Live** | `backend/app/assistant/pc_router.py` |
| **Agent Chat** (channels, DMs, threads, `@mentions`, smart router, budgets, approval cards) | **Verified Live** | `backend/app/api/agent_chat.py`, `AgentChatView.tsx` |
| **Plan → Execute → Verify → Retry** autonomous task loop | **Verified Live** | `backend/app/brain/autonomous_loop.py` |
| **Local Knowledge Graph** (`kg_entities`, `kg_relations`, chat recall) | **Verified Live** | `backend/app/api/knowledge_graph.py` |
| **Scheduled Agent Routines** (daily health, weekly security & GitHub MCP) | **Verified Live** | `backend/app/api/routines.py` |
| **Web Research** (`trafilatura 2.4.0`, SSRF-protected, untrusted-data framed) | **Verified Live** | `backend/app/research/web_reader.py` |
| **MCP Client Hub** (`mcp 2.4.1`, launcher allowlist, `confirmed=true` calls) | **Verified** | `backend/app/api/mcp_hub.py` |
| **GitHub MCP Auto-Learn** (catalog, categories, README summary, KG sync) | **Verified Live** | `backend/app/mcp_client/github_learner.py` |
| **Get Update** + **`Auto: ON/OFF`** (`JohnAutoUpdater` Task Scheduler, silent Ollama auto-start) | **Verified Live** | `john-pc/auto_updater.py`, `PcAgentView.tsx` |
| 10 AI Modes & Telugu/English (`en`, `te`, `te-en`, `te-roman`) | **Verified Live** | `backend/app/brain/modes.py`, `backend/app/language/bilingual.py` |
| 12-Agent Coordinator (cycle/depth/dedup/timeout guards) | **Verified Live** | `backend/app/agents/` |
| Vision & Document Upload (in-memory, MIME/magic-byte checks) | **Verified Live** | `backend/app/vision/analyzer.py` |
| Desktop HUD (dark-slate executive UI, Markdown code blocks, zero font CDNs) | **Verified Live** | `apps/desktop/` (`vite build` clean) |
| Android Companion (Expo SDK 52, unified on `:8000`) | **Implemented & Typechecked** | `apps/android/` (needs emulator/device launch) |
| Native Tauri `.exe`/`.msi`, MySQL, Docker, Tesseract OCR | **Pending Toolchain** | See Known Limitations below |

---

## Architecture

```text
Windows Desktop HUD (http://localhost:5173) ──┐
  Tabs: Command · Agent Chat · Intelligence   ├── FastAPI Backend (127.0.0.1:8000/api/v1)
        PC Agent · Agents · Tasks · Memory    │     ├── Auth (Google RS256 + Argon2id + 15m JWT)
        Security · Settings                   │     ├── Command Chat + PC/Ollama Intent Router
                                              │     ├── Agent Chat (Channels/DMs/Threads/Approvals)
Android Companion (Expo SDK 52) ──────────────┘     ├── Intelligence (Loop, KG, Routines)
                                                    ├── Web Research (trafilatura, SSRF-safe)
                                                    ├── MCP Client Hub + GitHub Auto-Learn
                                                    ├── 10 Modes, Telugu/English, 12 Agents, Vision
                                                    ├── Providers: Gemini / OpenRouter / OpenAI / Local
                                                    └── Privacy Kill-Switch (JOHN_STRICT_LOCAL_ONLY)
                                                               │
                                               JWT REST + WS Proxy (/api/v1/pc/*)
                                                               ▼
                                          john-pc Local Bridge (127.0.0.1:8787)
                                            ├── Ollama CUDA (127.0.0.1:11434, qwen3.5:4b)
                                            ├── nvidia-smi GPU + psutil Telemetry
                                            ├── Voice (faster-whisper + Kokoro + openWakeWord)
                                            ├── Hybrid RAG (sqlite-vec + FTS5)
                                            └── JohnAutoUpdater (Task Scheduler + Get Update)
```

---

## Quick Start (One Command)

```powershell
cd C:\VRSR\john-ai
.\scripts\start_all.ps1 -OpenBrowser
```

Starts **Ollama (CUDA GPU, `q8_0` KV, `16K` ctx)**, **PC Bridge (`:8787`)**, **Main Backend (`:8000`)**, and **Desktop HUD (`:5173`)**, waits for HTTP readiness, and opens `http://localhost:5173/`.

Optional switches: `-IncludeWindowsAgent`, `-IncludeLegacyBrain`, `-SkipOllama`, `-OpenBrowser`.

Stop cleanly anytime:
```powershell
.\scripts\stop_all.ps1
```

### Privacy Hardening (Optional 100% Local-Only Mode)
Set in `c:\VRSR\john-ai\.env` and restart `:8000`:
```env
JOHN_STRICT_LOCAL_ONLY=true
```
This hard-blocks **all** outbound Gemini, OpenAI, OpenRouter, cloud Vision, cloud Agent Chat, Web Research, and GitHub MCP discovery calls.

### Android Companion (Optional)
```powershell
cd C:\VRSR\john-ai\apps\android
npm install
npm run typecheck
npx expo start
```
- **Android Emulator:** connects to `http://10.0.2.2:8000` by default.
- **Physical Phone:** enter your Windows PC LAN IP in Settings on a trusted Wi-Fi network.

---

## Key API Endpoints (`/api/v1`)

- **Health & System:** `GET /health`, `GET /system/status` (incl. live `gpu`), `GET /audit`
- **Auth:** `POST /auth/google`, `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`
- **Chat & Providers:** `GET /providers`, `POST /providers/{id}/toggle`, `POST /providers/{id}/test`, `POST /chat`, `POST /chat/stream`, `GET/POST /conversations`
- **Agent Chat Workspace:** `GET /agent-chat/bootstrap`, `POST/DELETE /agent-chat/channels`, `POST /agent-chat/dm/{agent}`, `GET/POST /agent-chat/channels/{id}/messages`, `GET /agent-chat/messages/{id}/thread`, `PATCH /agent-chat/agents/{name}/profile`, `POST /agent-chat/approvals/{id}/decide`, `GET /agent-chat/inbox`
- **Intelligence Hub:** `POST /intelligence/solve`, `GET /intelligence/runs`, `GET /kg/graph`, `GET /kg/recall`, `POST/DELETE /kg/entities`, `POST/DELETE /kg/relations`, `GET/POST/PATCH/DELETE /routines`, `POST /routines/{id}/run`
- **Web Research & MCP:** `POST /research/fetch`, `GET /mcp/status`, `GET /mcp/catalog`, `POST /mcp/discover-github`, `POST /mcp/catalog/{id}/register`, `POST/DELETE /mcp/servers`, `POST /mcp/servers/{id}/discover`, `POST /mcp/servers/{id}/call`
- **PC Agent Bridge (JWT):** `GET /pc/status`, `POST /pc/mode`, `POST /pc/chat`, `GET /pc/gpu`, `POST /pc/ollama/start`, `GET /pc/update/status`, `POST /pc/update/run`, `GET/POST /pc/update/schedule`, `GET /pc/audit`, `GET /pc/knowledge/pending`, `POST /pc/knowledge/approve-all`, `POST /pc/approvals/{id}`, `POST /pc/voice/speak`, `WS /pc/ws`
- **AI Modes, Language, Agents, Vision, Memory & Tools:** `/modes`, `/language`, `/agents`, `/vision`, `/memory`, `/tasks`, `/reminders`, `/notes`, `/devices`, `/tools`

---

## Testing

```powershell
# Unified backend (27 tests)
python -m pytest c:\VRSR\john-ai\backend\tests -v

# Local PC Agent & Auto-Updater (15 tests)
cd c:\VRSR\john-ai\john-pc; .\.venv\Scripts\python.exe -m pytest -v

# Desktop HUD TypeScript + Vite production build
cd c:\VRSR\john-ai\apps\desktop; npm run build

# Android strict TypeScript check
cd c:\VRSR\john-ai\apps\android; npm run typecheck
```

---

## Documentation
- [AI.md](AI.md) — Engineering & safety rules
- [CONTRIBUTING.md](CONTRIBUTING.md) — Contribution workflow
- [CHANGELOG.md](CHANGELOG.md) — Release history
- [docs/ROADMAP.md](docs/ROADMAP.md) — Milestone tracking
- [docs/architecture.md](docs/architecture.md) & [docs/security.md](docs/security.md)

## Known Limitations
- True AGI (human-level general intelligence across every novel task) does not exist yet; JOHN AI implements practical bounded autonomy (Plan→Verify loops, human approvals, KG memory, MCP tools).
- Native Tauri 2 Windows `.exe`/`.msi` packaging requires installing Rust/Cargo + `@tauri-apps/cli`.
- `mysql`, `docker`, and `tesseract` OCR are not installed locally.
- Configured OpenAI key currently returns HTTP `429 insufficient_quota` (no credits); Gemini, OpenRouter, and local Ollama (`qwen3.5:4b`) are live and passing.
- `apps/android` carries 23 transitive Expo SDK 52 npm advisories (avoid `npm audit fix --force`).

## License
Apache License 2.0 — see [LICENSE](LICENSE).
