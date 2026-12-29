"""Vision and document upload routes (in-memory, permission-explicit, validated)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.auth.rate_limit import limit_api
from app.database.models import User
from app.database.session import get_db
from app.vision.analyzer import MAX_IMAGE_BYTES, analyze_upload, vision_capabilities

router = APIRouter(prefix="/vision", tags=["vision"])


@router.get("/status")
def get_vision_status() -> dict:
    return vision_capabilities()


@router.post("/analyze")
async def analyze_file(
    file: UploadFile = File(...),
    prompt: str = Form(default="Describe and summarize this upload accurately."),
    language: str = Form(default="auto"),
    use_cloud: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(limit_api),
) -> dict:
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded file exceeds the 5 MB limit.",
        )
    try:
        result = await analyze_upload(
            filename=file.filename or "upload",
            content_type=file.content_type or "",
            data=data,
            prompt=prompt,
            language=language,
            use_cloud=use_cloud,
        )
    except OverflowError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        record_audit_event(
            db,
            user_id=current_user.id,
            event_type="vision",
            resource=file.filename or "upload",
            action="analyze",
            status="denied",
            details=str(exc),
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="vision",
        resource=result["kind"],
        action="analyze",
        status="success",
        details=f"engine={result['engine']} size={result['size_bytes']}",
    )
    return result
