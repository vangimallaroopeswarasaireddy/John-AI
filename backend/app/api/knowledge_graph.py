"""Local SQLite Knowledge Graph Memory (entities, relations, neighborhood recall).

100% local, user-scoped, secret-screened. Zero external services or embeddings required.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import KgEntity, KgRelation, User
from app.database.session import get_db

router = APIRouter(prefix="/kg", tags=["knowledge-graph"])

_SECRET_RE = re.compile(
    r"(?:\bsk-[A-Za-z0-9_\-]{20,}\b|\bAIza[0-9A-Za-z_\-]{30,}\b|"
    r"\b(?:password|passwd|api[_\s-]?key|secret[_\s-]?key|access[_\s-]?token)\s*[:=]\s*\S+)",
    re.I,
)

EntityType = Literal["person", "project", "tool", "preference", "goal", "concept", "decision"]


class EntityCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    entity_type: EntityType = "concept"
    summary: str = Field(default="", max_length=1000)
    source: str = Field(default="user", max_length=80)


class RelationCreateRequest(BaseModel):
    source_id: int
    relation: str = Field(min_length=1, max_length=80)
    target_id: int
    note: str = Field(default="", max_length=300)


def _reject_secret(text: str) -> None:
    if _SECRET_RE.search(text or ""):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rejected: possible API key, password, or secret detected. Never store secrets in the Knowledge Graph.",
        )


def _serialize_entity(e: KgEntity) -> dict[str, Any]:
    return {
        "id": e.id,
        "name": e.name,
        "entity_type": e.entity_type,
        "summary": e.summary,
        "source": e.source,
        "created_at": e.created_at.isoformat(),
        "updated_at": e.updated_at.isoformat(),
    }


def _serialize_relation(r: KgRelation, names: dict[int, str]) -> dict[str, Any]:
    return {
        "id": r.id,
        "source_id": r.source_id,
        "source_name": names.get(r.source_id, f"#{r.source_id}"),
        "relation": r.relation,
        "target_id": r.target_id,
        "target_name": names.get(r.target_id, f"#{r.target_id}"),
        "note": r.note,
        "created_at": r.created_at.isoformat(),
    }


def recall_kg_facts(db: Session, user_id: int, query_text: str, limit: int = 8) -> list[str]:
    """Return compact grounded relation lines relevant to query_text for chat/agent context."""
    tokens = [
        t.lower()
        for t in re.findall(r"[a-zA-Z0-9_\u0C00-\u0C7F]{3,}", query_text or "")
        if t.lower() not in {"the", "and", "for", "with", "that", "this", "what", "how", "are", "you"}
    ][:10]
    entities = (
        db.query(KgEntity)
        .filter(KgEntity.user_id == user_id)
        .order_by(KgEntity.updated_at.desc())
        .limit(120)
        .all()
    )
    if not entities:
        return []

    entity_map = {e.id: e for e in entities}
    matched_ids: set[int] = set()
    if tokens:
        for e in entities:
            hay = f"{e.name} {e.entity_type} {e.summary}".lower()
            if any(tok in hay for tok in tokens):
                matched_ids.add(e.id)
    else:
        matched_ids = {e.id for e in entities[:5]}

    if not matched_ids:
        return []

    relations = (
        db.query(KgRelation)
        .filter(
            KgRelation.user_id == user_id,
            or_(KgRelation.source_id.in_(matched_ids), KgRelation.target_id.in_(matched_ids)),
        )
        .order_by(KgRelation.id.desc())
        .limit(limit)
        .all()
    )

    lines: list[str] = []
    for e_id in list(matched_ids)[:5]:
        ent = entity_map.get(e_id)
        if ent:
            extra = f": {ent.summary[:120]}" if ent.summary else ""
            lines.append(f"[{ent.entity_type}] {ent.name}{extra}")
    for rel in relations:
        src = entity_map.get(rel.source_id)
        dst = entity_map.get(rel.target_id)
        if src and dst:
            note = f" ({rel.note[:80]})" if rel.note else ""
            lines.append(f"{src.name} --{rel.relation}--> {dst.name}{note}")
    return lines[:limit]


@router.get("/graph")
def get_graph(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    entities = (
        db.query(KgEntity)
        .filter(KgEntity.user_id == current_user.id)
        .order_by(KgEntity.updated_at.desc())
        .all()
    )
    relations = (
        db.query(KgRelation)
        .filter(KgRelation.user_id == current_user.id)
        .order_by(KgRelation.id.desc())
        .all()
    )
    names = {e.id: e.name for e in entities}
    return {
        "entity_count": len(entities),
        "relation_count": len(relations),
        "entities": [_serialize_entity(e) for e in entities],
        "relations": [_serialize_relation(r, names) for r in relations],
    }


@router.get("/recall")
def recall_endpoint(
    q: str = Query(default="", max_length=240),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    facts = recall_kg_facts(db, current_user.id, q, limit=12)
    return {"query": q, "count": len(facts), "facts": facts}


@router.post("/entities", status_code=status.HTTP_201_CREATED)
def create_entity(
    payload: EntityCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _reject_secret(payload.name)
    _reject_secret(payload.summary)

    clean_name = payload.name.strip()
    existing = (
        db.query(KgEntity)
        .filter(
            KgEntity.user_id == current_user.id,
            KgEntity.name.ilike(clean_name),
        )
        .first()
    )
    if existing is not None:
        existing.entity_type = payload.entity_type
        if payload.summary.strip():
            existing.summary = payload.summary.strip()
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(existing)
        return _serialize_entity(existing)

    entity = KgEntity(
        user_id=current_user.id,
        name=clean_name,
        entity_type=payload.entity_type,
        summary=payload.summary.strip(),
        source=payload.source.strip() or "user",
    )
    db.add(entity)
    db.commit()
    db.refresh(entity)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="knowledge_graph",
        resource=f"entity:{entity.id}",
        action="create",
        status="success",
        details=f"type={entity.entity_type}",
    )
    return _serialize_entity(entity)


@router.delete("/entities/{entity_id}")
def delete_entity(
    entity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ent = (
        db.query(KgEntity)
        .filter(KgEntity.id == entity_id, KgEntity.user_id == current_user.id)
        .first()
    )
    if ent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")
    db.delete(ent)
    db.commit()
    return {"deleted": True, "id": entity_id}


@router.post("/relations", status_code=status.HTTP_201_CREATED)
def create_relation(
    payload: RelationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _reject_secret(payload.relation)
    _reject_secret(payload.note)
    if payload.source_id == payload.target_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot relate an entity to itself.")

    src = (
        db.query(KgEntity)
        .filter(KgEntity.id == payload.source_id, KgEntity.user_id == current_user.id)
        .first()
    )
    dst = (
        db.query(KgEntity)
        .filter(KgEntity.id == payload.target_id, KgEntity.user_id == current_user.id)
        .first()
    )
    if src is None or dst is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source or target entity not found.")

    clean_rel = re.sub(r"\s+", "_", payload.relation.strip().lower())
    rel = KgRelation(
        user_id=current_user.id,
        source_id=src.id,
        relation=clean_rel,
        target_id=dst.id,
        note=payload.note.strip(),
    )
    db.add(rel)
    db.commit()
    db.refresh(rel)
    return _serialize_relation(rel, {src.id: src.name, dst.id: dst.name})


@router.delete("/relations/{relation_id}")
def delete_relation(
    relation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rel = (
        db.query(KgRelation)
        .filter(KgRelation.id == relation_id, KgRelation.user_id == current_user.id)
        .first()
    )
    if rel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relation not found.")
    db.delete(rel)
    db.commit()
    return {"deleted": True, "id": relation_id}
