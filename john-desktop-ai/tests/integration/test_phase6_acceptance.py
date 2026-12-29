"""Phase 6 acceptance test: 'Open Notepad, type Hello john and verify the text.' (mocked)."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import task_manager as tm_mod  # noqa: E402
from app.core.planner import PlannedAction, TaskPlan, compute_plan_hash  # noqa: E402
from app.core.verifier import VerificationResult  # noqa: E402
from app.main import app  # noqa: E402
from app.security.approvals import approval_store  # noqa: E402
from app.security.policy import policy_engine  # noqa: E402


def _notepad_plan() -> TaskPlan:
    plan = TaskPlan(
        objective="Open Notepad, type Hello john and verify the text.",
        summary="Launch Notepad, type greeting, capture screen, and verify via OCR.",
        actions=[
            PlannedAction(
                step=1,
                action_type="open_app",
                description="Launch Notepad",
                params={"app": "notepad"},
                risk_level="low",
                requires_approval=True,
            ),
            PlannedAction(
                step=2,
                action_type="type_text",
                description="Type Hello john",
                params={"text": "Hello john"},
                risk_level="medium",
                requires_approval=True,
            ),
            PlannedAction(
                step=3,
                action_type="capture_screen",
                description="Capture desktop screenshot",
                params={"monitor": 1},
                risk_level="low",
                requires_approval=False,
            ),
            PlannedAction(
                step=4,
                action_type="verify_text",
                description="Verify Hello john is visible",
                params={"expected_text": "Hello john"},
                risk_level="low",
                requires_approval=False,
            ),
        ],
        verification="OCR confirms 'Hello john' is visible.",
    )
    plan.plan_hash = compute_plan_hash(plan)
    return plan


def test_acceptance_open_notepad_type_and_verify(monkeypatch):
    executed_steps: list[str] = []

    def _fake_exec(action):
        executed_steps.append(action.action_type)
        if action.action_type == "capture_screen":
            return {"action": "capture_screen", "width": 1280, "height": 720, "format": "jpeg", "image_base64": "ZmFrZQ=="}
        if action.action_type == "verify_text":
            return {"action": "verify_text", "expected_text": "Hello john"}
        return {"action": action.action_type, "ok": True}

    def _fake_verify(_img, expected):
        return VerificationResult(verified=True, method="ocr", details=f"Verified '{expected}'.")

    monkeypatch.setattr(tm_mod, "execute_action", _fake_exec)
    monkeypatch.setattr(tm_mod, "verify_text_in_screenshot", _fake_verify)
    policy_engine.set_emergency_stop(False)

    plan = _notepad_plan()
    task = tm_mod.task_manager.create_task(
        "Open Notepad, type Hello john and verify the text.",
        plan,
        read_only_override=False,
    )
    assert task.status == "pending_approval"

    token, _ttl = approval_store.issue(task.plan_hash)
    done = tm_mod.task_manager.execute_task(task.task_id, token, read_only_override=False)

    assert done.status == "completed"
    assert executed_steps == ["open_app", "type_text", "capture_screen", "verify_text"]
    assert done.verification is not None
    assert done.verification["verified"] is True


def test_api_task_cancellation_and_invalid_token():
    plan = TaskPlan(
        objective="Capture screen",
        summary="Read-only screenshot capture.",
        actions=[
            PlannedAction(
                step=1,
                action_type="capture_screen",
                description="Capture primary monitor",
                params={"monitor": 1},
                risk_level="low",
                requires_approval=True,
            )
        ],
        verification="Screenshot captured.",
    )
    plan.plan_hash = compute_plan_hash(plan)

    with TestClient(app) as client:
        res = client.post(
            "/api/v1/tasks",
            json={"instruction": "Capture screen", "plan": plan.model_dump(mode="json")},
        )
        assert res.status_code == 200
        assert res.json()["status"] == "pending_approval"
        task_id = res.json()["task_id"]

        # Invalid token must be rejected
        exec_res = client.post(
            "/api/v1/actions/execute",
            json={"task_id": task_id, "approval_token": "invalid-token-value-12345"},
        )
        assert exec_res.status_code == 403

        # Cancel succeeds
        cancel_res = client.post(f"/api/v1/tasks/{task_id}/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "cancelled"
