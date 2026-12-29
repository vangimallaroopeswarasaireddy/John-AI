# Roadmap — JOHN AI BRAIN 2.0

| Module | Status | Notes |
|---|---|---|
| Master Brain Orchestrator | **Completed** | Real trace across Security, Language, Memory, Research + local model |
| Multi-Agent System (11 agents) | **Completed** | All 11 real agents + SQLite `agent_runs` logging & metrics |
| Telugu / English / Roman Telugu Intelligence | **Completed** | Script + Roman Telugu detector, preference, glossary, approved corrections |
| Global Internet Intelligence & Update Manager | **Completed** | Opt-in HTTPS allowlist, HTML sanitization, freshness tracking, pause/resume, summaries |
| Hybrid RAG + Vector Cosine Search | **Completed** | SQLite chunks + embeddings cosine similarity + delete/citations |
| Continuous Learning & Knowledge Gaps | **Completed** | Feedback metrics, auto gap logging, resolution, JSONL export |
| Model Training Registry | **Completed** | Consented deduped datasets, 6 GB VRAM QLoRA recipe, approve/deploy/rollback |
| Brain 2.0 Dashboard UI | **Completed** | React + TS + Vite dashboard built & verified |
| Scheduled Background Cron Runner | Planned | Hook into `update_manager.refresh_source()` once live internet sources are opted in |
| Live Ollama Embedding Pipeline | Planned | Call `nomic-embed-text` automatically on index once Ollama is installed |
| Offline QLoRA Execution Script | Planned | Run exported JSONL through `peft`/`trl` externally on GPU |
| Android Client Sync Views | Planned | Connect Android Expo app to `/api/v1/brain/*` |
