# JOHN AI Security Model

## Authentication & Sessions
- Password hashing prefers **Argon2id** (`argon2-cffi`). If running locally without `argon2-cffi`, the backend warns loudly and uses Python's standard-library `scrypt` (`hashlib.scrypt`) with per-user random salt and constant-time comparison (`hmac.compare_digest`). Install `argon2-cffi` in all production deployments.
- Access tokens are short-lived HS256 JWTs (`JOHN_ACCESS_TOKEN_MINUTES`, default 30 min).
- Refresh tokens are cryptographically random opaque tokens stored hashed (SHA-256) in the database and rotated on every `/api/v1/auth/refresh` call. Revoking a session immediately invalidates its refresh token.

## Tool Authorization
- Tools declare a `RiskLevel`:
  - `read_only`: Safe system telemetry or read-only lookups.
  - `safe_action`: Launching allow-listed applications or websites.
  - `requires_confirmation`: Actions requiring explicit `confirmed: true` from the user.
  - `restricted`: Blocked by default.
- Arbitrary shell execution (`cmd.exe`, `powershell.exe`, `sh -c`) from LLM output is strictly prohibited.

## Data & Secret Protection
- All AI provider API keys stay in server environment variables.
- Frontend clients only receive public provider availability metadata (`configured: boolean`, model name list).
- Rate limiting protects auth and AI endpoints from abuse.
- Security-relevant events are written to the `audit_logs` table.
