# Changelog

All notable changes to **JOHN AI** are recorded chronologically here.

## [0.3.0] — 2026-12-29

### Added
- **Unified Two-in-One PC Agent Bridge (`:8787` → `:8000`):** Added JWT-protected `/api/v1/pc/*` REST + authenticated `/api/v1/pc/ws` WebSocket proxy relaying live CPU/RAM/Disk/Battery/GPU telemetry, modes, audit rows, pending RAG articles, and instant approval popup toasts into `PcAgentView.tsx`.
- **Command Chat PC/Ollama Routing:** Added `backend/app/assistant/pc_router.py` so live hardware queries (`"CPU usage"`, `"battery level"`, `"open windows"`) and explicit `"ask ollama"` commands route directly to `john-pc` from Command chat (REST + SSE) without corrupting conversation provider settings.
- **Agent Chat Multi-Agent Workspace (original Apache-2.0):** Added `agent_workspace_channels`, `agent_chat_profiles`, `agent_chat_approvals`, and `agent_chat_messages` tables, `backend/app/api/agent_chat.py`, and 3-pane `AgentChatView.tsx` featuring `#general`/`#engineering`/`#pc-ops`, 12-agent DMs, threads, `@mention` autocomplete, smart auto-router, monthly USD budgets, security/policy gates, and inline Approve/Decline cards.
- **Intelligence Hub (`IntelligenceView.tsx`):**
  - **Plan → Execute → Verify → Retry Loop** (`backend/app/brain/autonomous_loop.py`, `/api/v1/intelligence/*`) with read-only execution, step verification, prompt-injection halt, and `approval_gate` pause for risky goals.
  - **Local Knowledge Graph Memory** (`kg_entities`, `kg_relations`, `/api/v1/kg/*`) with secret blocking and automatic neighborhood recall injected into Command chat & the Task Loop.
  - **Scheduled Agent Routines** (`agent_routines`, `/api/v1/routines/*`) with background ticker posting real reports into Agent Chat channels (seeded paused: Daily System & GPU Health Check, Weekly Security & Policy Audit, Weekly GitHub MCP Auto-Discovery).
- **Web Research & Official MCP Client Hub:** Installed `trafilatura 2.4.0` and `mcp 2.4.1`; added SSRF-protected `POST /api/v1/research/fetch`, allowlisted MCP launcher hub (`/api/v1/mcp/*`, explicit `confirmed=true` tool calls), and **GitHub MCP Auto-Learn** (`backend/app/mcp_client/github_learner.py`, `/api/v1/mcp/discover-github`, `/api/v1/mcp/catalog`) syncing discovered MCP repos into the Knowledge Graph without cloning or executing untrusted code.
- **GPU Monitoring, `START GPU`, `Get Update` & `Auto: ON/OFF`:** Added live `nvidia-smi` GPU telemetry (`john_core.py`, `tools/registry.py`), Ollama `/api/ps` VRAM offload %, one-click `START GPU` (`/api/v1/pc/ollama/start`), on-demand `Get Update` (`/api/v1/pc/update/run`), Task Scheduler `Auto: ON/OFF` toggle (`/api/v1/pc/update/schedule`), and silent Ollama auto-start + console-python pip audit fix in `john-pc/auto_updater.py`.
- **Privacy Hardening:** Removed Google Fonts CDN from `apps/desktop/index.html`, added `<meta name="referrer" content="no-referrer" />`, stripped `HTTP-Referer`/`X-Title` headers from `openrouter.py`, and added the `JOHN_STRICT_LOCAL_ONLY` egress kill-switch across Gemini, OpenAI, OpenRouter, Vision, Agent Chat, Web Research, and GitHub MCP discovery.
- **Professional Dark-Slate Desktop UI:** Replaced neon-cyan grids and Orbitron headings across every view with a clean obsidian/slate executive theme (`Segoe UI Variable` + `Cascadia Code`), refined `JohnCore` orb and `Waveform`, and added a zero-dependency safe Markdown renderer (`MessageBody.tsx`) with copyable code blocks.
- **One-Click Launchers:** Upgraded `scripts/start_all.ps1` (IPv4+IPv6 listener detection, fixed PowerShell single-quoting for `OLLAMA_KV_CACHE_TYPE='q8_0'`, readiness waits) and added `scripts/stop_all.ps1`.
- **Hardened `.gitignore`:** Excluded `*.db-wal`, `*.db-shm`, `john-pc/models/`, `*.onnx`, `*.bin`, `john-pc/screenshot_*.png`, `john-pc/update_status.json`, and `john-pc/update.log`.

## [0.2.0] — 2026-12-25

### Added
- **Google Sign-In (Desktop + Backend + Android):** RS256 ID-token verification against Google JWKS (`POST /api/v1/auth/google`), strict `aud`/`iss`/`exp`/`email_verified` validation, public `google_client_id` exposed via `/api/v1/health`, and replaced email/password tabs in `apps/desktop` with Google Identity Services.
- **Argon2id & Live Telemetry:** Installed `argon2-cffi 25.1.0` (true Argon2id hashing) and `psutil 7.2.2` (live CPU/RAM/battery telemetry).
- **10 AI Modes & Telugu/English Intelligence (Milestone B):** Added `backend/app/brain/modes.py` (`auto`, `fast`, `thinking`, `research`, `coding`, `voice`, `vision`, `learning`, `agent`, `offline`), `backend/app/language/bilingual.py` (`en`, `te`, `te-en`, `te-roman`), additive SQLAlchemy tables (`user_preferences`, `language_terms`, `language_corrections`), REST routes in `backend/app/api/brain.py`, and mode/language selectors in the Desktop HUD.
- **12-Agent Coordinator (Milestone C):** Added `backend/app/agents/` with all 12 required agents including the new **`DataAnalysisAgent`** (safe pure-Python CSV/JSON/numeric profiler), circular-delegation detection, max depth (`4`), dedup cooldown (`1.5s`), per-agent timeouts, `agent_runs` DB persistence, `/api/v1/agents` API, and **Agents** tab in the Desktop HUD.
- **Vision & Document Analysis (Milestone D):** Implemented in-memory `POST /api/v1/vision/analyze` and `GET /api/v1/vision/status` with MIME/magic-byte/size validation, PNG dimension inspection, optional Tesseract OCR, optional Gemini Vision VQA, and safe UTF-8 `.txt`/`.md`/`.csv`/`.json` preview/analysis. Wired file/image upload into both Desktop HUD and Android.
- **Phase 6 Safe Windows Automation:** Upgraded `windows-agent/agent.py` (v0.2.0) and `backend/app/tools/registry.py` with allowlisted app launching, approved-directory filename search, sanitized note creation/listing, and interactive controls in `SecurityView.tsx`.
- **Unified Android Companion (Milestone E):** Upgraded `apps/android` (Expo SDK 52) to connect to `:8000` with Google Sign-In, `expo-secure-store` tokens, 10 AI Modes, Telugu/English, tasks/notes, memory, 12 Agents, image picker upload, `expo-speech` TTS, and device registration. Installed dependencies (`886` packages) and verified strict `tsc --noEmit`.
- **Governance & Migrations (Milestone A):** Switched root `LICENSE` to **Apache-2.0**, lowered default `john_access_token_minutes` from `30` to `15`, added `backend/migrations/versions/0001_initial_schema.py` covering all 14 tables, added `CONTRIBUTING.md`, `CHANGELOG.md`, and updated `README.md`, `AI.md`, and `docs/ROADMAP.md`.

### Known Limitations
- Native Tauri 2 Windows `.exe`/`.msi` build requires installing Rust/Cargo + `@tauri-apps/cli`.
- Offline Ollama inference, MySQL server, Docker (SWE-bench), and Tesseract OCR are not installed locally.
- Standalone `windows-agent` daemon is not auto-started while `.env` contains the placeholder `WINDOWS_AGENT_TOKEN`.
- `npm install` in `apps/android` reported 23 transitive Expo SDK 52 advisories (not force-upgraded to preserve SDK compatibility).

## [0.1.0] — Initial Platform
- FastAPI backend with JWT auth, rotating refresh tokens, Gemini/OpenAI/OpenRouter adapters, SSE chat streaming, memory CRUD with secret blocking, tasks/reminders/notes, device registry, rate limiting, and audit logs.
- React + TypeScript + Vite + Tailwind Desktop HUD, `john-desktop-ai` (Ollama computer-use agent), `john-ai-brain` v2.0 (companion prototype), and `testing/` 100k catalog + 6 verified starter HF datasets.
