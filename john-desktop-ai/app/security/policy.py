"""Policy engine enforcing allowlists, action caps, read-only default, and emergency stop."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import get_settings
from app.core.planner import TaskPlan

ALLOWED_ACTION_TYPES = frozenset(
    {
        "open_app",
        "type_text",
        "press_key",
        "press_shortcut",
        "click_mouse",
        "move_mouse",
        "scroll_mouse",
        "capture_screen",
        "verify_text",
        "wait",
        "read_file",
    }
)

READ_ONLY_ACTION_TYPES = frozenset({"capture_screen", "verify_text", "wait", "read_file"})


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason: str
    requires_approval: bool


class PolicyEngine:
    def __init__(self) -> None:
        self.emergency_stop_active: bool = False

    def set_emergency_stop(self, active: bool) -> bool:
        self.emergency_stop_active = bool(active)
        return self.emergency_stop_active

    def validate_plan(self, plan: TaskPlan, *, read_only_override: bool | None = None) -> PolicyDecision:
        if self.emergency_stop_active:
            return PolicyDecision(
                allowed=False,
                reason="Global emergency stop is active. Reset emergency stop before proceeding.",
                requires_approval=True,
            )

        settings = get_settings()
        read_only = settings.read_only_mode if read_only_override is None else read_only_override

        if len(plan.actions) > settings.max_actions_per_task:
            return PolicyDecision(
                allowed=False,
                reason=f"Plan has {len(plan.actions)} actions, exceeding limit ({settings.max_actions_per_task}).",
                requires_approval=True,
            )

        needs_approval = False
        for action in plan.actions:
            kind = action.action_type.strip().lower()
            if kind not in ALLOWED_ACTION_TYPES:
                return PolicyDecision(
                    allowed=False,
                    reason=f"Step {action.step} uses disallowed action_type '{action.action_type}'.",
                    requires_approval=True,
                )
            if read_only and kind not in READ_ONLY_ACTION_TYPES:
                return PolicyDecision(
                    allowed=False,
                    reason=(
                        f"Step {action.step} ('{kind}') is blocked because read_only_mode is active."
                    ),
                    requires_approval=True,
                )
            if action.requires_approval or kind not in READ_ONLY_ACTION_TYPES:
                needs_approval = True

        return PolicyDecision(
            allowed=True,
            reason="Plan passes policy validation.",
            requires_approval=needs_approval,
        )


policy_engine = PolicyEngine()
