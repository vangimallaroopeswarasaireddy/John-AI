# API Specification — JOHN AI BRAIN 2.0 (`/api/v1`)

## Master Brain & Core
- `GET /health`, `GET /system`, `GET /database/tables`
- `GET /brain/status` — Live Brain 2.0 state, real counts, privacy & training flags
- `POST /brain/orchestrate` — Run Master Brain across Security, Language, Memory, Research + local model

## Multi-Agent System
- `GET /agents` — All 11 registered agents + real execution metrics
- `GET /agents/runs` — Real SQLite `agent_runs` history
- `POST /agents/{agent_name}/run` — Execute a specialized agent and log run

## Telugu & English Intelligence
- `POST /language/detect` — Detects `en`, `te`, `te-en`, `te-roman`
- `GET / PUT /language/preference` — Persisted language preference
- `GET / POST /language/terms` — Learned bilingual glossary
- `GET / POST /language/corrections`, `DELETE /language/corrections/{id}` — Approved phrasing corrections
- `POST /language/translate` — Local-model translation using approved glossary

## Global Internet Intelligence & Update Manager
- `GET /updates/status`, `POST /updates/pause`, `POST /updates/resume`
- `POST /updates/refresh` — Opt-in HTTPS allowlisted fetch + HTML sanitization + index
- `GET /updates/history`, `GET /updates/summary?window=daily|weekly`

## Knowledge Base (RAG + Vector Search)
- `GET /knowledge/documents`, `DELETE /knowledge/documents/{id}`
- `POST /knowledge/index`, `POST /knowledge/search`
- `POST /knowledge/embeddings`, `POST /knowledge/embeddings/search` (cosine similarity)

## Continuous Learning & Model Training
- `POST /learning/feedback`, `GET /learning/metrics`, `GET /learning/history`, `GET /learning/export-dataset`
- `GET /learning/gaps`, `POST /learning/gaps/{id}/resolve`
- `GET / POST /training/datasets`, `DELETE /training/datasets/{id}`
- `POST /training/datasets/{id}/samples` (deduped SHA-256 + secret check)
- `GET /training/datasets/{id}/export` (JSONL)
- `GET /training/qlora-config` (6 GB VRAM offline NF4 QLoRA recipe)
- `GET / POST /training/models`
- `POST /training/models/{id}/approve`, `/deploy`, `/rollback`

## Security, Approvals, Tools, Voice & Vision
- `GET /approvals`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject`
- `GET /tools`, `POST /actions/execute`, `POST /actions/stop`, `GET /audit`
- `GET /voice/status`, `POST /voice/mute`, `POST /voice/interrupt`
- `GET /vision/status`, `POST /vision/analyze`, `POST /vision/ocr`
