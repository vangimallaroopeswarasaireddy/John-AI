"""Scheduled Agent Routines API & lightweight in-app runner.

Executes real specialist checks on demand or on schedule and posts grounded summaries
into Agent Chat channels (#general, #pc-ops, #engineering).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.base import AgentContext
from app.agents.orchestrator import agent_coordinator
from app.api.agent_chat import _ensure_seeded as _ensure_agent_chat_seeded
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import AgentChatMessage, AgentRoutine, AgentWorkspaceChannel, User
from app.database.session import get_db
from app.tools.registry import tool_registry

router = APIRouter(prefix="/routines", tags=["routines"])

Cadence = Literal["daily", "weekly", "interval_hours"]

_DEFAULT_ROUTINES: tuple[dict[str, Any], ...] = (
    {
        "name": "Daily System & GPU Health Check",
        "channel_slug": "pc-ops",
        "agent_name": "automation",
        "prompt": "Check live CPU, RAM, GPU VRAM/temp, and tool policy status.",
        "cadence": "daily",
        "interval_hours": 24,
        "enabled": False,
        "use_llm": False,
    },
    {
        "name": "Weekly Security & Policy Audit",
        "channel_slug": "general",
        "agent_name": "security",
        "prompt": "Verify Argon2id auth backend, emergency stop state, and active policies.",
        "cadence": "weekly",
        "interval_hours": 168,
        "enabled": False,
        "use_llm": False,
    },
    {
        "name": "Weekly GitHub MCP Auto-Discovery",
        "channel_slug": "general",
        "agent_name": "research",
        "prompt": "Discover trending AI MCP servers on GitHub and update the MCP Catalog & Knowledge Graph.",
        "cadence": "weekly",
        "interval_hours": 168,
        "enabled": False,
        "use_llm": False,
    },
)


class RoutineCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    channel_slug: str = Field(default="general", min_length=2, max_length=60)
    agent_name: str = Field(default="master", min_length=2, max_length=40)
    prompt: str = Field(min_length=2, max_length=2000)
    cadence: Cadence = "daily"
    interval_hours: int = Field(default=24, ge=1, le=720)
    enabled: bool = False
    use_llm: bool = False


class RoutineUpdateRequest(BaseModel):
    enabled: bool | None = None
    cadence: Cadence | None = None
    interval_hours: int | None = Field(default=None, ge=1, le=720)
    prompt: str | None = Field(default=None, min_length=2, max_length=2000)


def _ensure_seeded(db: Session, user_id: int) -> None:
    count = db.query(AgentRoutine).filter(AgentRoutine.user_id == user_id).count()
    if count > 0:
        return
    for r in _DEFAULT_ROUTINES:
        db.add(AgentRoutine(user_id=user_id, **r))
    db.commit()


def _serialize(r: AgentRoutine) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "channel_slug": r.channel_slug,
        "agent_name": r.agent_name,
        "prompt": r.prompt,
        "cadence": r.cadence,
        "interval_hours": r.interval_hours,
        "enabled": r.enabled,
        "use_llm": r.use_llm,
        "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
        "last_status": r.last_status,
        "last_summary": r.last_summary,
        "created_at": r.created_at.isoformat(),
    }


def _interval_for_routine(r: AgentRoutine) -> timedelta:
    if r.cadence == "weekly":
        return timedelta(days=7)
    if r.cadence == "interval_hours":
        return timedelta(hours=max(1, r.interval_hours))
    return timedelta(days=1)


async def execute_routine(db: Session, routine: AgentRoutine) -> dict[str, Any]:
    _ensure_agent_chat_seeded(db, routine.user_id)
    ch = (
        db.query(AgentWorkspaceChannel)
        .filter(
            AgentWorkspaceChannel.user_id == routine.user_id,
            AgentWorkspaceChannel.slug == routine.channel_slug,
        )
        .first()
    )
    if ch is None:
        ch = (
            db.query(AgentWorkspaceChannel)
            .filter(AgentWorkspaceChannel.user_id == routine.user_id)
            .first()
        )

    # Special real handler for GitHub MCP Auto-Discovery routine
    if "mcp" in routine.name.lower() and "github" in routine.name.lower():
        from app.mcp_client.github_learner import discover_and_learn_mcps

        try:
            res = await discover_and_learn_mcps(
                db,
                user_id=routine.user_id,
                query="topic:mcp-server",
                limit=10,
                fetch_readmes=True,
                save_to_kg=True,
                post_to_chat=True,
            )
            routine.last_run_at = datetime.now(timezone.utc)
            routine.last_status = "ok"
            routine.last_summary = (
                f"Learned {res['learned_count']} MCP repos ({res['added']} new, {res['updated']} updated)."
            )
            db.commit()
            db.refresh(routine)
            return {
                "routine": _serialize(routine),
                "posted_message_id": None,
                "output_summary": routine.last_summary,
            }
        except Exception as exc:
            routine.last_run_at = datetime.now(timezone.utc)
            routine.last_status = "error"
            routine.last_summary = str(exc)[:380]
            db.commit()
            db.refresh(routine)
            return {
                "routine": _serialize(routine),
                "posted_message_id": None,
                "output_summary": routine.last_summary,
            }

    out, run_id = await agent_coordinator.run_agent(
        routine.agent_name,
        AgentContext(user_id=routine.user_id, message=routine.prompt, db=db),
        allow_duplicate=True,
    )

    extra_note = ""
    if routine.agent_name == "automation":
        try:
            st = tool_registry.execute("system.status", {})
            gpu = st.get("gpu") or {}
            gpu_txt = (
                f", GPU {gpu.get('utilization_gpu_percent')}% ({gpu.get('memory_used_mb')}/{gpu.get('memory_total_mb')} MiB, {gpu.get('temperature_c')}°C)"
                if gpu.get("available")
                else ""
            )
            extra_note = f"\nLive telemetry: CPU {st.get('cpu_percent')}%, RAM {st.get('ram_percent')}%{gpu_txt}"
        except Exception:
            pass

    body = f"**[Routine: {routine.name}]**\n{out.summary}{extra_note}"
    posted_msg_id = None
    if ch is not None:
        msg = AgentChatMessage(
            channel_id=ch.id,
            author_type="agent",
            author_name=routine.agent_name,
            content=body,
            routed_by="routine",
            provider="scheduler",
            model=routine.cadence,
            trace_json=json.dumps([{"routine_id": routine.id, "agent_run_id": run_id, "status": out.status}]),
        )
        db.add(msg)
        db.flush()
        posted_msg_id = msg.id

    routine.last_run_at = datetime.now(timezone.utc)
    routine.last_status = out.status
    routine.last_summary = (out.summary + extra_note.replace("\n", " "))[:390]
    db.commit()
    db.refresh(routine)

    record_audit_event(
        db,
        user_id=routine.user_id,
        event_type="routine",
        resource=f"routine:{routine.id}",
        action="run",
        status="success" if out.status == "ok" else "denied",
        details=f"agent={routine.agent_name} channel={routine.channel_slug}",
    )
    return {
        "routine": _serialize(routine),
        "posted_message_id": posted_msg_id,
        "output_summary": body,
    }


async def run_due_routines_once(db: Session) -> int:
    """Execute any enabled routines whose interval has elapsed."""
    now = datetime.now(timezone.utc)
    rows = db.query(AgentRoutine).filter(AgentRoutine.enabled.is_(True)).all()
    ran = 0
    for r in rows:
        due = r.last_run_at is None
        if not due and r.last_run_at is not None:
            last_ts = r.last_run_at if r.last_run_at.tzinfo else r.last_run_at.replace(tzinfo=timezone.utc)
            due = (now - last_ts) >= _interval_for_routine(r)
        if due:
            try:
                await execute_routine(db, r)
                ran += 1
            except Exception:
                pass
    return ran


@router.get("")
def list_routines(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _ensure_seeded(db, current_user.id)
    rows = (
        db.query(AgentRoutine)
        .filter(AgentRoutine.user_id == current_user.id)
        .order_by(AgentRoutine.id.asc())
        .all()
    )
    return {"routines": [_serialize(r) for r in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_routine(
    payload: RoutineCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if agent_coordinator.get_agent(payload.agent_name) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown agent '{payload.agent_name}'.")
    r = AgentRoutine(
        user_id=current_user.id,
        name=payload.name.strip(),
        channel_slug=payload.channel_slug.strip().lower(),
        agent_name=payload.agent_name.strip().lower(),
        prompt=payload.prompt.strip(),
        cadence=payload.cadence,
        interval_hours=payload.interval_hours,
        enabled=payload.enabled,
        use_llm=payload.use_llm,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return _serialize(r)


@router.patch("/{routine_id}")
def update_routine(
    routine_id: int,
    payload: RoutineUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = (
        db.query(AgentRoutine)
        .filter(AgentRoutine.id == routine_id, AgentRoutine.user_id == current_user.id)
        .first()
    )
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found.")
    if payload.enabled is not None:
        r.enabled = payload.enabled
    if payload.cadence is not None:
        r.cadence = payload.cadence
    if payload.interval_hours is not None:
        r.interval_hours = payload.interval_hours
    if payload.prompt is not None:
        r.prompt = payload.prompt.strip()
    db.commit()
    db.refresh(r)
    return _serialize(r)


@router.delete("/{routine_id}")
def delete_routine(
    routine_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = (
        db.query(AgentRoutine)
        .filter(AgentRoutine.id == routine_id, AgentRoutine.user_id == current_user.id)
        .first()
    )
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found.")
    db.delete(r)
    db.commit()
    return {"deleted": True, "id": routine_id}


@router.post("/{routine_id}/run")
async def run_routine_now(
    routine_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = (
        db.query(AgentRoutine)
        .filter(AgentRoutine.id == routine_id, AgentRoutine.user_id == current_user.id)
        .first()
    )
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found.")
    return await execute_routine(db, r)
