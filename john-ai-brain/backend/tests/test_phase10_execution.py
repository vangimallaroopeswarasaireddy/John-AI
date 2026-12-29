"""Phase 10 acceptance tests: full approval -> execute -> verify loop (mocked safely)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.brain.orchestrator import brain_orchestrator  # noqa: E402
from app.brain.planner import PlanStep, TaskPlan, compute_plan_hash  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.security.policy import policy_engine  # noqa: E402
from app.tools import registry as reg_mod  # noqa: E402
from app.verification import engine as ver_mod  # noqa: E402


def test_computer_control_acceptance_open_notepad_and_verify(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "phase10_accept.db"))
    get_settings.cache_clear()
    policy_engine.set_emergency_stop(False)

    async def _fake_plan(_instruction: str) -> TaskPlan:
        plan = TaskPlan(
            objective="Open Notepad and type Hello john.",
            summary="Open Notepad, type Hello john.",
            steps=[
                PlanStep(step=1, action_type="open_app", description="Open Notepad", params={"app": "notepad"}),
                PlanStep(step=2, action_type="type_text", description="Type Hello john", params={"text": "Hello john"}),
            ],
            verification="OCR confirms Hello john.",
            model_used="qwen3.5:4b",
        )
        plan.plan_hash = compute_plan_hash(plan)
        return plan

    monkeypatch.setattr(brain_orchestrator, "plan_task", _fake_plan)
    monkeypatch.setattr(reg_mod.subprocess, "Popen", lambda args, shell=False: SimpleNamespace(pid=777))
    monkeypatch.setitem(
        reg_mod.tool_registry._tools,
        "type_text",
        reg_mod.ToolSpec(
            "type_text",
            "Mocked type text",
            "medium",
            True,
            lambda params: {"typed_length": len(params["text"])},
        ),
    )
    monkeypatch.setattr(ver_mod, "run_ocr", lambda _b64: {"ok": True, "text": "Hello john", "error": None})

    try:
        with TestClient(app) as client:
            task = client.post("/api/v1/tasks", json={"instruction": "Open Notepad and type Hello john."}).json()
            planned = client.post(f"/api/v1/tasks/{task['id']}/plan").json()
            approval_id = planned["approval_id"]
            plan_hash = planned["plan"]["plan_hash"]

            approved = client.post(f"/api/v1/approvals/{approval_id}/approve").json()
            token = approved["approval_token"]

            exec_res = client.post(
                "/api/v1/actions/execute",
                json={
                    "task_id": task["id"],
                    "plan_hash": plan_hash,
                    "approval_token": token,
                    "actions": [
                        {"action_type": "open_app", "params": {"app": "notepad"}},
                        {"action_type": "type_text", "params": {"text": "Hello john"}},
                    ],
                },
            )
            assert exec_res.status_code == 200
            assert exec_res.json()["status"] == "completed"
            assert len(exec_res.json()["results"]) == 2

            # Verify replay is blocked
            replay = client.post(
                "/api/v1/actions/execute",
                json={
                    "task_id": task["id"],
                    "plan_hash": plan_hash,
                    "approval_token": token,
                    "actions": [{"action_type": "wait", "params": {"seconds": 0}}],
                },
            )
            assert replay.status_code == 403

            ver = ver_mod.verify_expected_text("ZmFrZQ==", "Hello john")
            assert ver.verified is True
    finally:
        get_settings.cache_clear()
