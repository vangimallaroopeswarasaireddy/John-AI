"""Phase 8 security tests for john AI Brain: policy, SQLite approvals, replay/tamper, audit redaction."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.brain.planner import PlanStep, TaskPlan, compute_plan_hash  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.security.approvals import consume_approval_token, create_approval_request  # noqa: E402
from app.security.audit import redact_secrets  # noqa: E402
from app.security.policy import PolicyEngine  # noqa: E402


def test_policy_and_emergency_stop():
    pe = PolicyEngine()
    bad_plan = TaskPlan(
        objective="Bad",
        summary="Bad",
        steps=[PlanStep(step=1, action_type="shell", description="Run shell")],
        verification="None",
    )
    assert pe.check_plan(bad_plan, read_only_override=False).allowed is False

    ro_plan = TaskPlan(
        objective="Shot",
        summary="Shot",
        steps=[PlanStep(step=1, action_type="capture_screen", description="Capture")],
        verification="Done",
    )
    assert pe.check_plan(ro_plan, read_only_override=True).allowed is True
    pe.set_emergency_stop(True)
    assert pe.check_plan(ro_plan, read_only_override=True).allowed is False


def test_sqlite_approval_flow_and_replay_protection(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "phase8_sec.db"))
    get_settings.cache_clear()
    try:
        plan = TaskPlan(
            objective="Open Notepad",
            summary="Open Notepad",
            steps=[PlanStep(step=1, action_type="open_app", description="Launch", params={"app": "notepad"})],
            verification="Check window",
        )
        plan.plan_hash = compute_plan_hash(plan)

        with TestClient(app) as client:
            t_res = client.post("/api/v1/tasks", json={"instruction": "Open Notepad"})
            task_id = t_res.json()["id"]
            appr = create_approval_request(task_id, plan.plan_hash)

            pend = client.get("/api/v1/approvals")
            assert pend.status_code == 200
            assert len(pend.json()["approvals"]) == 1

            ok_appr = client.post(f"/api/v1/approvals/{appr['id']}/approve")
            assert ok_appr.status_code == 200
            token = ok_appr.json()["approval_token"]

            # Tampered hash blocked
            assert consume_approval_token(token, "0" * 64)[0] is False
            # Valid hash consumed once
            assert consume_approval_token(token, plan.plan_hash)[0] is True
            # Replay blocked
            assert consume_approval_token(token, plan.plan_hash)[0] is False

            # Emergency stop + audit log
            assert client.post("/api/v1/actions/stop", json={"active": True}).json()["emergency_stop_active"] is True
            audit = client.get("/api/v1/audit")
            assert audit.status_code == 200
            assert len(audit.json()["events"]) >= 2
            client.post("/api/v1/actions/stop", json={"active": False})
    finally:
        get_settings.cache_clear()


def test_audit_redacts_secrets():
    assert "SECRET" not in redact_secrets("password=SECRET api_key=sk-1234567890abcd")
