# Database Schema — JOHN AI BRAIN 2.0 (SQLite)

Migrations are versioned and tracked in `schema_migrations` ([migrations.py](../backend/app/database/migrations.py)).

## Schema Version 1 (Core — 17 tables)
`conversations`, `messages`, `tasks`, `task_steps`, `actions`, `approvals`, `memories`, `memory_sources`, `documents`, `document_chunks`, `embeddings`, `models`, `model_runs`, `tools`, `settings`, `audit_logs`, `feedback`.

## Schema Version 2 (Brain 2.0 Upgrade — 10 tables + document freshness columns)
- `schema_migrations` — Applied migration versions & timestamps
- `agent_runs` — Real execution history for all 11 specialized agents
- `knowledge_updates` — Internet refresh history, SHA-256 digest, chunk count, errors
- `knowledge_gaps` — Open/resolved gaps from zero-hit searches and low ratings
- `language_terms` — User-approved Telugu/English glossary
- `language_corrections` — User-approved grammar/phrasing corrections
- `training_datasets` — Consented fine-tuning datasets
- `training_samples` — Deduplicated (`UNIQUE(dataset_id, content_hash)`) training examples
- `model_versions` — Candidate/approved/deployed/rolled_back model version registry
- `external_agents` — Opt-in HTTPS external agent metadata (no local tool access)
- Added to `documents`: `content_hash`, `source_url`, `verified_source`, `published_at`, `fetched_at`, `stale_after_days`.
