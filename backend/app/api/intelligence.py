"""API routes for the Plan -> Execute -> Verify -> Retry autonomous task loop."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.brain.autonomous_loop import run_autonomous_loop
from app.database.models import AutonomousRun, User
from app.database.session import get_db

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


class SolveRequest(BaseModel):
    goal: str = Field(min_length=2, max_length=4000)
    use_llm: bool = True


@router.post("/solve")
async def solve_goal(
    payload: SolveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    result = await run_autonomous_loop(
        db,
        user_id=current_user.id,
        goal=payload.goal.strip(),
        use_llm=payload.use_llm,
    )
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="autonomous_loop",
        resource=f"run:{result['run_id']}",
        action="solve",
        status="denied" if result["status"] == "blocked" else "success",
        details=f"status={result['status']} steps={result['step_count']} ms={result['duration_ms']}",
    )
    return result


@router.get("/runs")
def list_runs(
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(AutonomousRun)
        .filter(AutonomousRun.user_id == current_user.id)
        .order_by(AutonomousRun.id.desc())
        .limit(limit)
        .all()
    )
    items = []
    for r in rows:
        try:
            steps = json.loads(r.steps_json)
        except Exception:
            steps = []
        items.append(
            {
                "run_id": r.run_id,
                "goal": r.goal,
                "status": r.status,
                "step_count": len(steps),
                "verified_steps": sum(1 for s in steps if s.get("verified")),
                "duration_ms": r.duration_ms,
                "summary": r.summary,
                "steps": steps,
                "created_at": r.created_at.isoformat(),
            }
        )
    return {"runs": items}
