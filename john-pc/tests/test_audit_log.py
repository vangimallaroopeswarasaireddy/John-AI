"""Unit tests for audit_log.py."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import audit_log  # noqa: E402


def test_log_and_fetch_events_newest_first(tmp_path: Path):
    db = tmp_path / "audit.db"
    id1 = audit_log.log_event(
        tool_name="get_system_status",
        arguments={},
        outcome_status="ok",
        result_preview="cpu=5.0",
        mode="offline",
        backend="local",
        duration_ms=12.34,
        db_path=db,
    )
    id2 = audit_log.log_event(
        tool_name="open_app",
        arguments={"app_name": "unknownapp"},
        outcome_status="blocked",
        result_preview="x" * 900,
        mode="auto",
        backend="local",
        approval_required=True,
        approved=False,
        db_path=db,
    )
    assert id2 > id1

    rows = audit_log.get_recent_events(limit=10, db_path=db)
    assert len(rows) == 2
    assert rows[0]["tool_name"] == "open_app"
    assert rows[0]["outcome_status"] == "blocked"
    assert rows[0]["approval_required"] == 1
    assert rows[0]["approved"] == 0
    assert len(rows[0]["result_preview"]) == audit_log.MAX_PREVIEW_CHARS
    assert rows[1]["tool_name"] == "get_system_status"
    assert rows[1]["approved"] is None


def test_require_approval_handler_and_invalid_values(tmp_path: Path):
    db = tmp_path / "audit.db"
    assert audit_log.require_approval("Proceed?", handler=lambda _: True) is True
    assert audit_log.require_approval("Proceed?", handler=lambda _: False) is False

    audit_log.log_event(
        tool_name="test_tool",
        arguments={"k": "v"},
        outcome_status="invalid_outcome",
        mode="weird_mode",
        backend="weird_backend",
        db_path=db,
    )
    row = audit_log.get_recent_events(limit=1, db_path=db)[0]
    assert row["mode"] == "offline"
    assert row["backend"] == "local"
    assert row["outcome_status"] == "error"
