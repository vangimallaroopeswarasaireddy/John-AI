"""Independent security policy engine for john AI Brain."""

from __future__ import annotations

from dataclasses import dataclass

from app.brain.planner import TaskPlan
from app.config import get_settings

ALLOWED_ACTIONS = frozenset(
    {"open_app", "type_text", "capture_screen", "verify_text", "wait", "read_file"}
)
READ_ONLY_ACTIONS = frozenset({"capture_screen", "verify_text", "wait", "read_file"})


@dataclass(frozen=True)
class PolicyResult:
    allowed: bool
    reason: str


class PolicyEngine:
    def __init__(self) -> None:
        self.emergency_stop_active: bool = False

    def set_emergency_stop(self, active: bool) -> bool:
        self.emergency_stop_active = bool(active)
        return self.emergency_stop_active

    def check_plan(self, plan: TaskPlan, *, read_only_override: bool | None = None) -> PolicyResult:
        if self.emergency_stop_active:
            return PolicyResult(False, "Global emergency stop is active.")
        read_only = get_settings().read_only_mode if read_only_override is None else read_only_override
        for step in plan.steps:
            kind = step.action_type.strip().lower()
            if kind not in ALLOWED_ACTIONS:
                return PolicyResult(False, f"Disallowed action '{step.action_type}' at step {step.step}.")
            if read_only and kind not in READ_ONLY_ACTIONS:
                return PolicyResult(False, f"Action '{kind}' blocked by read_only_mode.")
        return PolicyResult(True, "Plan passes policy check.")


policy_engine = PolicyEngine()
