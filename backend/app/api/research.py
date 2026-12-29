"""Grounded Web Research API (SSRF-protected, read-only, untrusted-data framed)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import KgEntity, User
from app.database.session import get_db
from app.research.web_reader import fetch_public_page

router = APIRouter(prefix="/research", tags=["research"])


class ResearchFetchRequest(BaseModel):
    url: str = Field(min_length=8, max_length=1000)
    save_to_kg: bool = False


@router.post("/fetch")
async def fetch_research_page(
    payload: ResearchFetchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        result = await fetch_public_page(payload.url)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        record_audit_event(
            db,
            user_id=current_user.id,
            event_type="research",
            resource="web_fetch",
            action="fetch",
            status="denied",
            details=str(exc)[:240],
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    saved_entity_id: int | None = None
    if payload.save_to_kg:
        summary = result["markdown"].replace("\n", " ")[:480]
        ent = KgEntity(
            user_id=current_user.id,
            name=result["title"][:150],
            entity_type="concept",
            summary=summary,
            source=result["url"][:78],
        )
        db.add(ent)
        db.commit()
        db.refresh(ent)
        saved_entity_id = ent.id

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="research",
        resource=result["url"][:115],
        action="fetch",
        status="success",
        details=f"chars={result['char_count']} saved_kg={saved_entity_id is not None}",
    )
    return {**result, "saved_kg_entity_id": saved_entity_id}
