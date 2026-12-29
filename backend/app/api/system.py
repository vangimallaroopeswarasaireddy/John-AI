"""Health, system status, integrations, vision status, and audit routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai_providers.registry import list_provider_info
from app.api.schemas import AuditLogOut
from app.auth.dependencies import get_current_user
from app.auth.security import HASH_BACKEND
from app.config import get_settings
from app.database.models import AuditLog, User
from app.database.session import get_db
from app.integrations import integration_status
from app.tools.registry import tool_registry, windows_agent_status
from app.vision import vision_status

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    providers = list_provider_info()
    configured_cloud = [p.id for p in providers if p.id != "local_status" and p.configured]
    google_client_id = settings.google_client_id.strip()
    return {
        "status": "online",
        "service": "JOHN AI Backend",
        "environment": settings.john_env,
        "password_hash_backend": HASH_BACKEND,
        "default_provider": settings.default_ai_provider,
        "configured_cloud_providers": configured_cloud,
        "google_auth_configured": bool(google_client_id),
        "google_client_id": google_client_id,
        "strict_local_only": settings.john_strict_local_only,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/system/status")
def system_status(current_user: User = Depends(get_current_user)) -> dict:
    _ = current_user
    settings = get_settings()
    status_data = tool_registry.execute("system.status")
    return {
        **status_data,
        "backend_status": "online",
        "active_provider": settings.default_ai_provider,
        "integrations": integration_status(),
        "vision": vision_status(),
        "windows_agent": windows_agent_status(),
    }


@router.get("/audit", response_model=list[AuditLogOut])
def get_audit_logs(
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    logs = (
        db.query(AuditLog)
        .filter((AuditLog.user_id == current_user.id) | (AuditLog.user_id.is_(None)))
        .order_by(AuditLog.id.desc())
        .limit(limit)
        .all()
    )
    return [AuditLogOut.model_validate(entry) for entry in logs]
