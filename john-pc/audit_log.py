"""SQLite action audit logger and reusable human-approval helper for JOHN PC Assistant."""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "audit.db"
MAX_PREVIEW_CHARS = 500

VALID_MODES = frozenset({"auto", "offline", "online"})
VALID_BACKENDS = frozenset({"local", "cloud", "system"})
VALID_OUTCOMES = frozenset({"ok", "blocked", "cancelled", "error"})


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    """Create the audit_events table and timestamp index if they do not exist."""
    conn = _connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_utc TEXT NOT NULL,
                mode TEXT NOT NULL,
                backend TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                arguments_json TEXT NOT NULL,
                approval_required INTEGER NOT NULL,
                approved INTEGER,
                outcome_status TEXT NOT NULL,
                result_preview TEXT NOT NULL,
                duration_ms REAL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_audit_events_timestamp
            ON audit_events (timestamp_utc DESC)
            """
        )
        conn.commit()
    finally:
        conn.close()


def log_event(
    *,
    tool_name: str,
    arguments: dict[str, Any] | str,
    outcome_status: str,
    result_preview: str = "",
    mode: str = "offline",
    backend: str = "local",
    approval_required: bool = False,
    approved: bool | None = None,
    duration_ms: float | None = None,
    db_path: Path | None = None,
) -> int:
    """Insert a single tool execution audit row and return its row ID."""
    safe_mode = mode if mode in VALID_MODES else "offline"
    safe_backend = backend if backend in VALID_BACKENDS else "local"
    safe_outcome = outcome_status if outcome_status in VALID_OUTCOMES else "error"

    if isinstance(arguments, str):
        args_json = arguments[:2000]
    else:
        try:
            args_json = json.dumps(arguments, ensure_ascii=False, sort_keys=True)[:2000]
        except TypeError:
            args_json = json.dumps(str(arguments), ensure_ascii=False)[:2000]

    preview = str(result_preview or "")[:MAX_PREVIEW_CHARS]
    approved_int: int | None = None if approved is None else (1 if approved else 0)
    now_utc = datetime.now(timezone.utc).isoformat()

    init_db(db_path)
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO audit_events (
                timestamp_utc, mode, backend, tool_name, arguments_json,
                approval_required, approved, outcome_status, result_preview, duration_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now_utc,
                safe_mode,
                safe_backend,
                str(tool_name)[:120],
                args_json,
                1 if approval_required else 0,
                approved_int,
                safe_outcome,
                preview,
                None if duration_ms is None else round(float(duration_ms), 2),
            ),
        )
        conn.commit()
        return int(cur.lastrowid or 0)
    finally:
        conn.close()


def require_approval(
    prompt_text: str,
    handler: Callable[[str], bool] | None = None,
) -> bool:
    """Pause at a human approval gate and return True only on explicit approval."""
    if handler is not None:
        return bool(handler(prompt_text))
    try:
        answer = input(f"[APPROVAL REQUIRED] {prompt_text} (y/n): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in {"y", "yes"}


def get_recent_events(limit: int = 20, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return the most recent audit log rows ordered newest first."""
    safe_limit = max(1, min(int(limit), 200))
    init_db(db_path)
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, timestamp_utc, mode, backend, tool_name, arguments_json,
                   approval_required, approved, outcome_status, result_preview, duration_ms
            FROM audit_events
            ORDER BY id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _main() -> int:
    parser = argparse.ArgumentParser(description="Inspect JOHN PC audit.db events.")
    parser.add_argument("--recent", type=int, default=10, help="Number of recent events to print.")
    args = parser.parse_args()
    events = get_recent_events(limit=args.recent)
    if not events:
        print("No audit events recorded yet.")
        return 0
    print(json.dumps(events, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
