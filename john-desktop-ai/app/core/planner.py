"""Structured task planner using the reasoning model (qwen3:4b).

Strictly generates validated action plans; NEVER executes any action itself.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.core.model_manager import ModelManager, model_manager

RiskLevel = Literal["low", "medium", "high"]


class PlannedAction(BaseModel):
    step: int = Field(ge=1, le=20)
    action_type: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1, max_length=400)
    params: dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel = "medium"
    requires_approval: bool = True


class TaskPlan(BaseModel):
    objective: str = Field(min_length=1, max_length=500)
    summary: str = Field(min_length=1, max_length=500)
    actions: list[PlannedAction] = Field(min_length=1, max_length=15)
    verification: str = Field(min_length=1, max_length=400)
    model_used: str = ""
    plan_hash: str = ""


_PLANNER_SYSTEM_PROMPT = """You are john Desktop AI's task planner.
Produce ONLY valid JSON matching this schema (no markdown fences, no prose outside JSON):
{
  "objective": "<short user goal>",
  "summary": "<one sentence plan summary>",
  "actions": [
    {
      "step": 1,
      "action_type": "open_app | type_text | capture_screen | verify_text | wait | read_file",
      "description": "<clear step description>",
      "params": {},
      "risk_level": "low | medium | high",
      "requires_approval": true
    }
  ],
  "verification": "<how completion will be verified visually or programmatically>"
}
Rules:
- Never propose arbitrary shell commands, eval(), or destructive deletions.
- Keep plans concise (1 to 8 steps).
- Set requires_approval=true for any action that interacts with apps, keyboard, mouse, or files."""


def compute_plan_hash(plan: TaskPlan) -> str:
    """Compute a deterministic SHA-256 hash over objective + actions for approval binding."""
    canonical = json.dumps(
        {
            "objective": plan.objective,
            "actions": [a.model_dump(mode="json") for a in plan.actions],
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_json_object(raw: str) -> str:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        return fence.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


async def generate_task_plan(
    instruction: str,
    *,
    manager: ModelManager | None = None,
    model_override: str | None = None,
) -> TaskPlan:
    active_manager = manager or model_manager
    raw_reply, used_model = await active_manager.chat_with_role(
        "reasoning",
        [
            {"role": "system", "content": _PLANNER_SYSTEM_PROMPT},
            {"role": "user", "content": instruction.strip()},
        ],
        model_override=model_override,
    )

    json_str = _extract_json_object(raw_reply)
    try:
        parsed = json.loads(json_str)
        plan = TaskPlan.model_validate(parsed)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(f"Reasoning model returned an invalid TaskPlan: {exc}") from exc

    plan.model_used = used_model
    plan.plan_hash = compute_plan_hash(plan)
    return plan
