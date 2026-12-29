"""Registered device management routes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.database.models import Device, User
from app.database.session import get_db

router = APIRouter(prefix="/devices", tags=["devices"])


class DeviceRegister(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    platform: Literal["windows", "android"] = "windows"


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    platform: str
    last_seen_at: datetime
    created_at: datetime


@router.get("", response_model=list[DeviceOut])
def list_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeviceOut]:
    rows = db.query(Device).filter(Device.user_id == current_user.id).order_by(Device.id.desc()).all()
    return [DeviceOut.model_validate(r) for r in rows]


@router.post("/register", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceRegister,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceOut:
    dev = Device(user_id=current_user.id, name=payload.name.strip(), platform=payload.platform)
    db.add(dev)
    db.commit()
    db.refresh(dev)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="device",
        resource=f"device:{dev.id}",
        action="register",
        status="success",
        details=f"{dev.name} ({dev.platform})",
    )
    return DeviceOut.model_validate(dev)


@router.delete("/{device_id}")
def remove_device(
    device_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    dev = db.query(Device).filter(Device.id == device_id, Device.user_id == current_user.id).first()
    if dev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    db.delete(dev)
    db.commit()
    return {"deleted": True, "id": device_id}
