# JOHN AI BRAIN 2.0

Hybrid, local-first, bilingual (**Telugu + English + Roman Telugu**), multi-agent AI intelligence engine for **Windows Desktop** and **Android** clients.

**Version:** 2.0.0  
**Core Distinction:** Internet updates refresh JOHN's **verified searchable knowledge base (RAG)** — they do **not** modify model weights automatically. Actual model fine-tuning uses approved, deduplicated datasets + offline **LoRA/QLoRA** recipes, requiring human approval before deployment and supporting rollback.

## Core Modules
1. **Master Brain** (`backend/app/brain/master.py`) — Central orchestration, context assembly, citations, safety checks.
2. **Multi-Agent System** (`backend/app/agents/`) — All 11 real specialized agents (`research`, `coding`, `language`, `learning`, `memory`, `verification`, `voice`, `vision`, `planning`, `security`, `automation`) logged to SQLite `agent_runs`.
3. **Telugu & English Intelligence** (`backend/app/language/bilingual.py`) — Telugu script, English, code-switching (`te-en`), Roman Telugu (`te-roman`), glossary, user-approved corrections, and language preference.
4. **Global Internet Intelligence & Update Manager** (`backend/app/network/updater.py`) — Opt-in HTTPS allowlist fetch, HTML script/tag sanitization, freshness tracking (`is_stale`), pause/resume, history, daily/weekly summaries.
5. **Hybrid Knowledge Engine (RAG)** (`backend/app/knowledge/engine.py`) — Overlapping chunking, SQLite FTS-free local term search, **cosine-similarity vector search** over SQLite `embeddings`, citations & delete controls.
6. **Continuous Learning** (`backend/app/learning/engine.py`) — Feedback metrics, open knowledge gap tracking (`low_rating_feedback` + zero-hit research queries), gap resolution, history.
7. **Model Training Registry** (`backend/app/training/manager.py`) — Consented Telugu-English datasets, SHA-256 deduplication, secret rejection, JSONL export, real 6 GB VRAM QLoRA recipe generator, model versioning, **human approval required before deploy**, and rollback.
8. **Brain 2.0 Dashboard** (`frontend/`) — Real-time status, agent monitor, Telugu/English workspace, research & updates, learning & training, approvals & security.

## Quick Start
```powershell
# Backend (127.0.0.1:8200)
cd john-ai-brain\backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8200

# Frontend (new terminal)
cd john-ai-brain\frontend
npm install
npm run dev
```

## Verification
```powershell
python -m pytest john-ai-brain\backend\tests -v
cd john-ai-brain\frontend
npm run build
```

See [ARCHITECTURE.md](docs/ARCHITECTURE.md), [API_SPEC.md](docs/API_SPEC.md), [DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md), [SECURITY.md](docs/SECURITY.md), and [ROADMAP.md](docs/ROADMAP.md).
