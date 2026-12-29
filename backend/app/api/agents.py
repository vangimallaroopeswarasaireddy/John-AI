"""REST endpoints for the unified 12-Agent Coordinator."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.base import AgentContext
from app.agents.orchestrator import agent_coordinator
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentRunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    metadata: dict[str, Any] = Field(default_factory=dict)


@router.get("")
def list_agents() -> dict:
    agents = agent_coordinator.list_agents()
    return {"count": len(agents), "agents": agents}


@router.get("/runs")
def list_agent_runs(
    agent_name: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "runs": agent_coordinator.list_runs(db, user_id=current_user.id, limit=limit, agent_name=agent_name),
        "metrics": agent_coordinator.metrics(db, user_id=current_user.id),
    }


@router.post("/{agent_name}/run")
async def run_agent(
    agent_name: str,
    payload: AgentRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ctx = AgentContext(
        user_id=current_user.id,
        message=payload.message,
        db=db,
        metadata=payload.metadata,
    )
    try:
        output, run_id = await agent_coordinator.run_agent(agent_name, ctx, allow_duplicate=False)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="agent",
        resource=agent_name,
        action="run",
        status="success" if output.status == "ok" else "denied",
        details=f"run_id={run_id} status={output.status}",
    )
    return {"run_id": run_id, **asdict(output)}
