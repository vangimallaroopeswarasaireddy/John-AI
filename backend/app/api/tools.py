"""Permission-controlled tools execution routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas import ToolExecuteRequest
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from pydantic import BaseModel

from app.tools.registry import tool_registry

router = APIRouter(prefix="/tools", tags=["tools"])


class EmergencyStopRequest(BaseModel):
    active: bool


@router.get("")
def list_tools(current_user: User = Depends(get_current_user)) -> dict:
    _ = current_user
    return {
        "emergency_stop_active": tool_registry.emergency_stop_active,
        "tools": tool_registry.list_tools(),
    }


@router.post("/emergency-stop")
def toggle_emergency_stop(
    payload: EmergencyStopRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    state = tool_registry.set_emergency_stop(payload.active)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="security",
        resource="automation",
        action="emergency_stop",
        status="success",
        details=f"active={state}",
    )
    return {"emergency_stop_active": state}


@router.post("/execute")
def execute_tool(
    payload: ToolExecuteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = tool_registry.execute(
            payload.name,
            payload.params,
            confirmed=payload.confirmed,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        record_audit_event(
            db,
            user_id=current_user.id,
            event_type="tool",
            resource=payload.name,
            action="execute",
            status="denied",
            details=str(exc),
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="tool",
        resource=payload.name,
        action="execute",
        status="success",
        details=f"confirmed={payload.confirmed}",
    )
    return {"tool": payload.name, "status": "ok", "result": result}
