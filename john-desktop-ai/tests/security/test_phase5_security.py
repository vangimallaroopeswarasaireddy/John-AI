"""Phase 5 security tests: policy engine, hash-bound approvals, emergency stop, audit redaction."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.planner import PlannedAction, TaskPlan, compute_plan_hash  # noqa: E402
from app.main import app  # noqa: E402
from app.security.approvals import ApprovalStore  # noqa: E402
from app.security.audit import redact_secrets  # noqa: E402
from app.security.policy import PolicyEngine  # noqa: E402


def _sample_plan(action_type: str = "open_app") -> TaskPlan:
    plan = TaskPlan(
        objective="Open Notepad",
        summary="Launch Notepad safely.",
        actions=[
            PlannedAction(
                step=1,
                action_type=action_type,
                description="Execute step",
                params={},
                risk_level="low",
                requires_approval=True,
            )
        ],
        verification="Verify window is visible.",
    )
    plan.plan_hash = compute_plan_hash(plan)
    return plan


def test_policy_blocks_disallowed_and_enforces_read_only():
    engine = PolicyEngine()
    assert engine.validate_plan(_sample_plan("shell"), read_only_override=False).allowed is False
    assert engine.validate_plan(_sample_plan("open_app"), read_only_override=True).allowed is False
    assert engine.validate_plan(_sample_plan("capture_screen"), read_only_override=True).allowed is True
    ok = engine.validate_plan(_sample_plan("open_app"), read_only_override=False)
    assert ok.allowed is True
    assert ok.requires_approval is True

    # Emergency stop blocks even read-only actions
    engine.set_emergency_stop(True)
    stopped = engine.validate_plan(_sample_plan("capture_screen"), read_only_override=True)
    assert stopped.allowed is False
    assert "emergency stop" in stopped.reason.lower()


def test_approval_token_binding_replay_and_expiry():
    store = ApprovalStore()
    plan = _sample_plan("open_app")
    token, _ttl = store.issue(plan.plan_hash, ttl_seconds=60)

    # Tampered hash rejected
    ok_bad, msg_bad = store.consume(token, "0" * 64)
    assert ok_bad is False
    assert "tamper" in msg_bad.lower()

    # Exact hash succeeds once
    ok_first, _ = store.consume(token, plan.plan_hash)
    assert ok_first is True

    # Replay rejected
    ok_replay, msg_replay = store.consume(token, plan.plan_hash)
    assert ok_replay is False
    assert "already been used" in msg_replay.lower()

    # Expired token rejected
    exp_token, _ = store.issue(plan.plan_hash, ttl_seconds=10)
    with store._lock:
        for rec in store._records.values():
            if rec.plan_hash == plan.plan_hash and not rec.used:
                rec.expires_at = time.monotonic() - 1
    ok_exp, msg_exp = store.consume(exp_token, plan.plan_hash)
    assert ok_exp is False
    assert "expired" in msg_exp.lower()


def test_secret_redaction_in_audit_log():
    raw = "Error using api_key=MYSECRET123 and token: sk-abcdefghijklmnop"
    cleaned = redact_secrets(raw)
    assert "MYSECRET123" not in cleaned
    assert "sk-abcdefghijklmnop" not in cleaned
    assert "[REDACTED]" in cleaned


def test_security_api_endpoints():
    plan = _sample_plan("open_app")
    with TestClient(app) as client:
        app_res = client.post("/api/v1/approvals", json={"plan_hash": plan.plan_hash})
        assert app_res.status_code == 200
        assert len(app_res.json()["approval_token"]) > 20

        stop_res = client.post("/api/v1/actions/stop", json={"active": True})
        assert stop_res.status_code == 200
        assert stop_res.json()["emergency_stop_active"] is True

        status_res = client.get("/api/v1/security/status")
        assert status_res.status_code == 200
        assert status_res.json()["emergency_stop_active"] is True
        assert len(status_res.json()["recent_audit_events"]) >= 2

        # Reset stop for cleanliness
        client.post("/api/v1/actions/stop", json={"active": False})
