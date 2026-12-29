"""User-approved persistent memory CRUD, search, and export routes."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.schemas import MemoryCreate, MemoryOut, MemoryUpdate
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import MemoryEntry, User
from app.database.session import get_db

router = APIRouter(prefix="/memory", tags=["memory"])

_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"),
    re.compile(r"\b(?:password|passwd|api[_\s-]?key|secret[_\s-]?key|access[_\s-]?token)\s*[:=]\s*\S+", re.I),
]


def _reject_if_secret(text: str) -> None:
    for pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Memory rejected: detected possible password, API key, or token. "
                    "Never store credentials or secrets in conversational memory."
                ),
            )


def _to_out(entry: MemoryEntry) -> MemoryOut:
    tags = [t.strip() for t in entry.tags_csv.split(",") if t.strip()]
    return MemoryOut(
        id=entry.id,
        category=entry.category,
        title=entry.title,
        content=entry.content,
        tags=tags,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


@router.get("", response_model=list[MemoryOut])
def list_memories(
    q: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=40),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MemoryOut]:
    query = db.query(MemoryEntry).filter(MemoryEntry.user_id == current_user.id)
    if category:
        query = query.filter(MemoryEntry.category == category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                MemoryEntry.title.ilike(like),
                MemoryEntry.content.ilike(like),
                MemoryEntry.tags_csv.ilike(like),
            )
        )
    entries = query.order_by(MemoryEntry.updated_at.desc()).all()
    return [_to_out(e) for e in entries]


@router.post("", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
def create_memory(
    payload: MemoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryOut:
    _reject_if_secret(payload.title)
    _reject_if_secret(payload.content)
    entry = MemoryEntry(
        user_id=current_user.id,
        category=payload.category,
        title=payload.title.strip(),
        content=payload.content.strip(),
        tags_csv=",".join(t.strip().lower() for t in payload.tags if t.strip()),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="memory",
        resource=f"memory:{entry.id}",
        action="create",
        status="success",
    )
    return _to_out(entry)


@router.patch("/{memory_id}", response_model=MemoryOut)
def update_memory(
    memory_id: int,
    payload: MemoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryOut:
    entry = (
        db.query(MemoryEntry)
        .filter(MemoryEntry.id == memory_id, MemoryEntry.user_id == current_user.id)
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found.")

    if payload.category is not None:
        entry.category = payload.category
    if payload.title is not None:
        _reject_if_secret(payload.title)
        entry.title = payload.title.strip()
    if payload.content is not None:
        _reject_if_secret(payload.content)
        entry.content = payload.content.strip()
    if payload.tags is not None:
        entry.tags_csv = ",".join(t.strip().lower() for t in payload.tags if t.strip())
    entry.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(entry)
    return _to_out(entry)


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    entry = (
        db.query(MemoryEntry)
        .filter(MemoryEntry.id == memory_id, MemoryEntry.user_id == current_user.id)
        .first()
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found.")
    db.delete(entry)
    db.commit()
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="memory",
        resource=f"memory:{memory_id}",
        action="delete",
        status="success",
    )
    return {"deleted": True, "id": memory_id}


@router.get("/export")
def export_memories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    entries = (
        db.query(MemoryEntry)
        .filter(MemoryEntry.user_id == current_user.id)
        .order_by(MemoryEntry.id.asc())
        .all()
    )
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "count": len(entries),
        "memories": [_to_out(e).model_dump(mode="json") for e in entries],
    }
