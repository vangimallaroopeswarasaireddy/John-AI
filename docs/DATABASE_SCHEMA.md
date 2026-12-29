# JOHN AI — Database Schema

SQLAlchemy ORM models live in [models.py](../backend/app/database/models.py) and support both **MySQL 8+** and **SQLite** (local dev).

| Table | Purpose | Key Columns |
|---|---|---|
| `users` | User accounts | `id`, `email`, `full_name`, `hashed_password`, `is_active`, `created_at` |
| `devices` | Registered Windows/Android devices | `id`, `user_id`, `name`, `platform`, `last_seen_at`, `created_at` |
| `refresh_tokens` | Rotating hashed refresh sessions | `id`, `user_id`, `token_hash`, `device_name`, `revoked`, `expires_at` |
| `conversations` | Chat threads | `id`, `user_id`, `title`, `provider`, `model`, `created_at`, `updated_at` |
| `messages` | Conversation messages | `id`, `conversation_id`, `role`, `content`, `provider`, `model`, `created_at` |
| `memory_entries` | User-approved persistent memory | `id`, `user_id`, `category`, `title`, `content`, `tags_csv`, `updated_at` |
| `tasks` | Personal tasks | `id`, `user_id`, `title`, `priority`, `completed`, `due_date`, `created_at` |
| `reminders` | Scheduled reminders | `id`, `user_id`, `title`, `remind_at`, `completed`, `created_at` |
| `notes` | Personal notes | `id`, `user_id`, `title`, `content`, `created_at`, `updated_at` |
| `audit_logs` | Security & tool execution audit trail | `id`, `user_id`, `event_type`, `resource`, `action`, `status`, `details`, `created_at` |

All user-owned records enforce `user_id` ownership validation on every API route.
