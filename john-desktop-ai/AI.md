# AI.md — Engineering Rules for john Desktop AI

## Mandatory Security Invariants
1. Keep the backend bound to `127.0.0.1`.
2. Keep `read_only_mode=True` as the default configuration.
3. Never use `eval()`, `exec()`, or `subprocess(..., shell=True)` on model output.
4. Every model-generated `TaskPlan` must pass `PolicyEngine.validate_plan()` and consume a valid, single-use, SHA-256 `plan_hash`-bound approval token before execution.
5. Never store passwords, API keys, or tokens in SQLite memory or audit logs.

## Hardware & Model Policy
- Target: 16 GB RAM / 6 GB VRAM (RTX 3050 6GB).
- Always unload the currently active model (`keep_alive=0`) before loading a different 4B model.
- Default context window: `4096`.

## Verification Policy
- Run `python -m pytest tests -v` in `john-desktop-ai/` after backend changes.
- Run `npm run build` in `john-desktop-ai/frontend/` after UI changes.
- Mock destructive automation actions during automated tests.
- Never fabricate model status, GPU telemetry, or test results.
