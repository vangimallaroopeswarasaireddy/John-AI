# JOHN AI — API Specification (`/api/v1`)

All endpoints except `/health`, `/providers`, `/voice/capabilities`, `/auth/register`, `/auth/login`, and `/auth/refresh` require `Authorization: Bearer <access_token>`.

## Health & Discovery
- `GET /api/v1/health` — Backend status, environment, password hash backend, configured cloud providers.
- `GET /api/v1/providers` — Available AI provider adapters and configuration state (never exposes keys).

## Authentication & Devices
- `POST /api/v1/auth/register` — Create user account and issue access + rotating refresh tokens.
- `POST /api/v1/auth/login` — Authenticate user and issue access + rotating refresh tokens.
- `POST /api/v1/auth/refresh` — Rotate a valid single-use refresh token.
- `POST /api/v1/auth/logout` — Revoke active refresh token(s).
- `GET /api/v1/auth/me` — Current authenticated user profile.
- `GET /api/v1/devices` — List registered devices for the current user.
- `POST /api/v1/devices/register` — Register a desktop or Android device.
- `DELETE /api/v1/devices/{id}` — Remove/revoke a registered device.

## Conversations & AI Chat
- `GET /api/v1/conversations` — List user conversations with message counts.
- `POST /api/v1/conversations` — Create a conversation.
- `GET /api/v1/conversations/{id}` — Fetch conversation detail and messages.
- `DELETE /api/v1/conversations/{id}` — Delete a conversation and its messages.
- `POST /api/v1/chat` — Non-streaming chat completion.
- `POST /api/v1/chat/stream` — Server-Sent Events streaming chat (`meta`, `delta`, `done`, `error`).

## Memory (User-Approved Only)
- `GET /api/v1/memory` — List/search memories (`?q=&category=`).
- `POST /api/v1/memory` — Save memory (blocks obvious secrets like API keys, passwords, tokens).
- `PATCH /api/v1/memory/{id}` — Edit memory.
- `DELETE /api/v1/memory/{id}` — Delete memory.
- `GET /api/v1/memory/export` — Export all memories as JSON.

## Productivity
- `GET/POST /api/v1/tasks` — List or create tasks.
- `PATCH/DELETE /api/v1/tasks/{id}` — Update status/priority or delete task.
- `GET/POST /api/v1/reminders` — List or create reminders.
- `DELETE /api/v1/reminders/{id}` — Delete reminder.
- `GET/POST /api/v1/notes` — List or create notes.
- `PATCH/DELETE /api/v1/notes/{id}` — Update or delete note.

## Tools, Emergency Stop & Audit
- `GET /api/v1/tools` — List registered tools, risk tiers, and emergency-stop state.
- `POST /api/v1/tools/execute` — Execute an enabled tool (enforces confirmation gates and emergency stop).
- `POST /api/v1/tools/emergency-stop` — Enable or reset the global automation emergency stop.
- `GET /api/v1/system/status` — Safe host telemetry & integration/vision status.
- `GET /api/v1/audit` — Recent security and tool audit log entries.

## Voice & Realtime
- `GET /api/v1/voice/capabilities` — Available STT/TTS engines.
- `POST /api/v1/voice/transcribe` — Audio transcription hook (`faster-whisper`).
- `POST /api/v1/voice/speak` — Speech synthesis hook (`Piper TTS`).
- `WS /api/v1/ws` — Realtime status WebSocket.
