# Security Posture — JOHN AI BRAIN 2.0

- **Untrusted Internet Content:** Scripts/styles/HTML tags are stripped before indexing. Retrieved knowledge is explicitly labeled untrusted reference data in Master Brain prompts and never allowed to override system instructions.
- **Prompt-Injection Checks:** `SecurityAgent` scans requests for instruction-override markers and blocks execution if flagged or if Emergency Stop is active.
- **Opt-In Network & Privacy:** `cloud_enabled=False` and `internet_updates_enabled=False` by default. Updates accept only HTTPS URLs on `ALLOWED_UPDATE_DOMAINS`.
- **Safe Training & Deployment:** Training datasets require explicit consent (`consented=True`), block secrets, and deduplicate by SHA-256. Model deployment **fails with HTTP 403** unless the version is explicitly approved first (`status='approved'`). Rollback restores any prior approved/rolled-back version.
- **Action Execution:** Allowlisted tools only, `shell=False`, single-use SHA-256 `plan_hash`-bound approval tokens, global Emergency Stop, secret-redacted audit logs.
- **Local Auth:** Bound strictly to `127.0.0.1:8200`; supports constant-time `BRAIN_API_TOKEN` session guard.
