# Architecture — JOHN AI BRAIN 2.0

```text
User (Telugu / English / Roman Telugu / Voice / Text)
       |
       v
JOHN Brain 2.0 Dashboard (Windows Desktop / Android API client)
       |  http://127.0.0.1:8200/api/v1
       v
JOHN Master Brain (backend/app/brain/master.py)
       |
       +--> AI Agent Orchestrator (11 real agents -> SQLite agent_runs)
       |      |-- Security Agent (policy, prompt-injection flags, Emergency Stop)
       |      |-- Language Agent (en, te, te-en, te-roman + glossary + corrections)
       |      |-- Memory Agent (approved, non-expired SQLite memories)
       |      |-- Research Agent (verified RAG retrieval -> gap logging)
       |      |-- Coding Agent | Planning Agent | Learning Agent
       |      |-- Verification Agent | Voice Agent | Vision Agent | Automation Agent
       |
       +--> Brain Update Manager (opt-in HTTPS allowlist -> HTML sanitize -> freshness)
       |      +--> Knowledge Database (documents, chunks, cosine vector embeddings)
       |
       +--> Continuous Learning (feedback ratings, knowledge gaps, evaluation history)
       +--> Model Training Registry (consented deduped datasets -> offline QLoRA -> approve -> deploy/rollback)
       +--> Controlled Approval Queue (single-use SHA-256 plan_hash tokens) -> Audit Log
```
