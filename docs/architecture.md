# JOHN AI Architecture

## Core Design Principles

1. **Modular Boundaries**: Every capability (orchestrator, providers, auth, memory, voice, vision, tools, integrations) lives in its own package with explicit interfaces.
2. **Backend-Centric Security**: Clients never store third-party AI API keys or execute privileged operations directly.
3. **Provider Agnosticism**: Switching between Gemini, OpenAI, and OpenRouter requires only a configuration or UI setting change.
4. **Zero-Trust Tooling**: The AI orchestrator can propose a tool call, but only the permission-controlled Tool Registry validates risk level, user confirmation, and allow-lists before executing.

## Modules

- `backend/app/assistant/`: Orchestrates system prompt construction, memory injection, conversation context assembly, and provider dispatch.
- `backend/app/ai_providers/`: Adapter classes implementing `BaseAIProvider` (`chat` and `stream_chat`).
- `backend/app/auth/`: Password hashing, JWT issuing, rotating refresh tokens, and rate limiting.
- `backend/app/memory/`: User-approved persistent memory store with search, CRUD, and JSON export.
- `backend/app/tools/`: Permission-controlled registry, risk tier enforcement, and audit recording.
- `backend/app/voice/`: Interfaces for speech-to-text (`faster-whisper`) and text-to-speech (`Piper TTS`).
- `backend/app/vision/`: Placeholder interfaces for OpenCV, OCR, and multimodal image Q&A (Phase 9).
- `backend/app/integrations/`: Interfaces for smart home, calendar, email, and external APIs (Phase 10).
- `backend/app/database/`: SQLAlchemy ORM models and session factory supporting both SQLite and MySQL 8+.
- `windows-agent/`: Local FastAPI micro-agent for Windows desktop telemetry and allow-listed actions.
- `apps/desktop/`: Tauri 2 + React + TypeScript + Vite desktop HUD client.
- `apps/android/`: React Native + Expo + NativeWind mobile companion client.
