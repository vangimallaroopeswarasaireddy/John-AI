"""Structured task planner producing SHA-256 hash-bound TaskPlans (never executes actions)."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.manager import ModelManager, model_manager
from app.models.router import ModelRouter, model_router

RiskLevel = Literal["low", "medium", "high"]


class PlanStep(BaseModel):
    step: int = Field(ge=1, le=20)
    action_type: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1, max_length=400)
    params: dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel = "medium"
    requires_approval: bool = True


class TaskPlan(BaseModel):
    objective: str = Field(min_length=1, max_length=500)
    summary: str = Field(min_length=1, max_length=500)
    steps: list[PlanStep] = Field(min_length=1, max_length=15)
    verification: str = Field(min_length=1, max_length=400)
    model_used: str = ""
    plan_hash: str = ""


_SYSTEM_PROMPT = """You are john AI Brain's planning engine.
Return ONLY valid JSON matching this schema (no markdown, no commentary):
{
  "objective": "<short goal>",
  "summary": "<one sentence summary>",
  "steps": [
    {
      "step": 1,
      "action_type": "open_app | type_text | capture_screen | verify_text | wait | read_file",
      "description": "<clear description>",
      "params": {},
      "risk_level": "low | medium | high",
      "requires_approval": true
    }
  ],
  "verification": "<how completion will be verified>"
}
Rules: Never propose arbitrary shell commands, eval(), or destructive deletions."""


def compute_plan_hash(plan: TaskPlan) -> str:
    canonical = json.dumps(
        {
            "objective": plan.objective,
            "steps": [s.model_dump(mode="json") for s in plan.steps],
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_json(raw: str) -> str:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        return fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


async def build_plan(
    instruction: str,
    *,
    manager: ModelManager | None = None,
    router: ModelRouter | None = None,
) -> TaskPlan:
    active_manager = manager or model_manager
    active_router = router or model_router
    decision = active_router.route(task_type="reasoning", privacy_level="local_only")
    res = await active_manager.chat(
        decision.model,
        [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": instruction.strip()},
        ],
    )
    try:
        parsed = json.loads(_extract_json(res.content))
        plan = TaskPlan.model_validate(parsed)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(f"Model returned invalid TaskPlan JSON: {exc}") from exc

    plan.model_used = res.model
    plan.plan_hash = compute_plan_hash(plan)
    return plan
