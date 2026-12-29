"""Security audit logging utility."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.models import AuditLog


def record_audit_event(
    db: Session,
    *,
    user_id: int | None,
    event_type: str,
    resource: str,
    action: str,
    status: str,
    details: str = "",
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        event_type=event_type[:60],
        resource=resource[:120],
        action=action[:80],
        status=status[:30],
        details=details[:2000],
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
