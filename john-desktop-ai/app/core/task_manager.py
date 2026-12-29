"""Bounded task lifecycle manager tying together planning, policy, approvals, execution, and verification."""

from __future__ import annotations

import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.automation.executor import execute_action
from app.core.planner import TaskPlan, compute_plan_hash
from app.core.verifier import verify_text_in_screenshot
from app.security.approvals import approval_store
from app.security.audit import audit_logger
from app.security.policy import policy_engine


@dataclass
class TaskRecord:
    task_id: str
    instruction: str
    status: str  # pending_approval | running | completed | failed | cancelled
    plan: dict[str, Any]
    plan_hash: str
    policy_allowed: bool
    policy_reason: str
    step_results: list[dict[str, Any]] = field(default_factory=list)
    verification: dict[str, Any] | None = None
    error: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TaskManager:
    def __init__(self) -> None:
        self._tasks: dict[str, TaskRecord] = {}
        self._plans: dict[str, TaskPlan] = {}
        self._lock = threading.Lock()

    def create_task(
        self,
        instruction: str,
        plan: TaskPlan,
        *,
        read_only_override: bool | None = None,
    ) -> TaskRecord:
        if not plan.plan_hash:
            plan.plan_hash = compute_plan_hash(plan)
        decision = policy_engine.validate_plan(plan, read_only_override=read_only_override)
        task_id = uuid.uuid4().hex[:12]
        record = TaskRecord(
            task_id=task_id,
            instruction=instruction.strip(),
            status="pending_approval" if decision.allowed else "failed",
            plan=plan.model_dump(mode="json"),
            plan_hash=plan.plan_hash,
            policy_allowed=decision.allowed,
            policy_reason=decision.reason,
            error=None if decision.allowed else decision.reason,
        )
        with self._lock:
            self._tasks[task_id] = record
            self._plans[task_id] = plan
        audit_logger.record(
            "task",
            "create",
            "allowed" if decision.allowed else "denied",
            f"task_id={task_id} hash={plan.plan_hash[:12]}...",
        )
        return record

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return [asdict(t) for t in reversed(list(self._tasks.values()))]

    def get_task(self, task_id: str) -> TaskRecord | None:
        with self._lock:
            return self._tasks.get(task_id)

    def cancel_task(self, task_id: str) -> TaskRecord:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise KeyError(f"Task '{task_id}' not found.")
            if task.status in ("completed", "failed"):
                return task
            task.status = "cancelled"
            task.updated_at = datetime.now(timezone.utc).isoformat()
        audit_logger.record("task", "cancel", "success", f"task_id={task_id}")
        return task

    def execute_task(
        self,
        task_id: str,
        approval_token: str,
        *,
        read_only_override: bool | None = None,
    ) -> TaskRecord:
        with self._lock:
            task = self._tasks.get(task_id)
            plan = self._plans.get(task_id)
        if task is None or plan is None:
            raise KeyError(f"Task '{task_id}' not found.")
        if task.status == "cancelled":
            raise PermissionError("Cannot execute a cancelled task.")

        decision = policy_engine.validate_plan(plan, read_only_override=read_only_override)
        if not decision.allowed:
            raise PermissionError(decision.reason)

        ok, msg = approval_store.consume(approval_token, task.plan_hash)
        if not ok:
            audit_logger.record("task", "execute", "denied", f"task_id={task_id} reason={msg}")
            raise PermissionError(msg)

        task.status = "running"
        task.updated_at = datetime.now(timezone.utc).isoformat()
        last_screenshot_b64: str | None = None

        try:
            for action in plan.actions:
                if task.status == "cancelled" or policy_engine.emergency_stop_active:
                    task.status = "cancelled"
                    task.error = "Execution stopped before completion."
                    audit_logger.record("task", "execute", "cancelled", f"task_id={task_id}")
                    return task

                result = execute_action(action)
                if action.action_type == "capture_screen":
                    last_screenshot_b64 = result.get("image_base64")
                elif action.action_type == "verify_text":
                    expected = str(result.get("expected_text", ""))
                    if not last_screenshot_b64:
                        raise RuntimeError("verify_text requires a prior capture_screen step.")
                    ver = verify_text_in_screenshot(last_screenshot_b64, expected)
                    task.verification = asdict(ver)
                    result["verification"] = task.verification
                    if not ver.verified:
                        task.step_results.append(
                            {"step": action.step, "action_type": action.action_type, "result": result}
                        )
                        task.status = "failed"
                        task.error = ver.details
                        task.updated_at = datetime.now(timezone.utc).isoformat()
                        audit_logger.record("task", "verify", "failed", f"task_id={task_id}")
                        return task

                # Strip raw base64 payload from persisted step summary to keep memory light
                summary_result = {k: v for k, v in result.items() if k != "image_base64"}
                task.step_results.append(
                    {
                        "step": action.step,
                        "action_type": action.action_type,
                        "result": summary_result,
                    }
                )

            task.status = "completed"
            task.updated_at = datetime.now(timezone.utc).isoformat()
            audit_logger.record("task", "execute", "success", f"task_id={task_id}")
            return task
        except Exception as exc:
            task.status = "failed"
            task.error = str(exc)
            task.updated_at = datetime.now(timezone.utc).isoformat()
            audit_logger.record("task", "execute", "error", f"task_id={task_id} err={exc}")
            return task


task_manager = TaskManager()
