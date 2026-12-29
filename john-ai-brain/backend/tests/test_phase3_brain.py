"""Phase 3 tests for john AI Brain: intent classification, planning, and SQLite task endpoints."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.brain.intent import classify_intent  # noqa: E402
from app.brain.orchestrator import brain_orchestrator  # noqa: E402
from app.brain.planner import PlanStep, TaskPlan, compute_plan_hash  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


def test_intent_classifier():
    assert classify_intent("Open Notepad and type Hello john").intent == "computer_action"
    assert classify_intent("Take a screenshot of my screen").intent == "vision"
    assert classify_intent("Debug this Python function").intent == "coding"
    assert classify_intent("Remember my preference for dark theme").intent == "memory_command"
    assert classify_intent("How are you today?").intent == "chat"


def test_task_create_plan_and_cancel(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "phase3_tasks.db"))
    get_settings.cache_clear()

    async def _fake_plan(_instruction: str) -> TaskPlan:
        plan = TaskPlan(
            objective="Open Notepad and type Hello john",
            summary="Open Notepad, type text, and verify.",
            steps=[
                PlanStep(
                    step=1,
                    action_type="open_app",
                    description="Open Notepad",
                    params={"app": "notepad"},
                    risk_level="low",
                    requires_approval=True,
                ),
                PlanStep(
                    step=2,
                    action_type="type_text",
                    description="Type Hello john",
                    params={"text": "Hello john"},
                    risk_level="medium",
                    requires_approval=True,
                ),
            ],
            verification="Capture screenshot and verify Hello john.",
            model_used="qwen3.5:4b",
        )
        plan.plan_hash = compute_plan_hash(plan)
        return plan

    monkeypatch.setattr(brain_orchestrator, "plan_task", _fake_plan)
    try:
        with TestClient(app) as client:
            created = client.post("/api/v1/tasks", json={"instruction": "Open Notepad and type Hello john"})
            assert created.status_code == 201
            assert created.json()["detected_intent"] == "computer_action"
            task_id = created.json()["id"]

            planned = client.post(f"/api/v1/tasks/{task_id}/plan")
            assert planned.status_code == 200
            body = planned.json()
            assert body["status"] == "planned"
            assert len(body["plan"]["plan_hash"]) == 64

            detail = client.get(f"/api/v1/tasks/{task_id}")
            assert detail.status_code == 200
            assert len(detail.json()["steps"]) == 2
            assert json.dumps(detail.json()["plan_hash"])

            cancelled = client.post(f"/api/v1/tasks/{task_id}/cancel")
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "cancelled"
    finally:
        get_settings.cache_clear()
