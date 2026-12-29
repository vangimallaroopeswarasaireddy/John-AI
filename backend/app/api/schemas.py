"""Pydantic request and response schemas for JOHN AI API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    is_active: bool
    created_at: datetime


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="Operator", min_length=1, max_length=120)
    device_name: str = Field(default="desktop", max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    device_name: str = Field(default="desktop", max_length=120)


class GoogleLoginRequest(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)
    device_name: str = Field(default="desktop", max_length=120)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=256)
    device_name: str = Field(default="desktop", max_length=120)


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserProfile


class ConversationCreate(BaseModel):
    title: str = Field(default="New Session", min_length=1, max_length=200)
    provider: str = Field(default="local_status", max_length=50)
    model: str | None = Field(default=None, max_length=120)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    content: str
    provider: str | None = None
    model: str | None = None
    created_at: datetime


class ConversationSummary(BaseModel):
    id: int
    title: str
    provider: str
    model: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


class ChatRequest(BaseModel):
    conversation_id: int | None = None
    message: str = Field(min_length=1, max_length=8000)
    provider: str | None = Field(default=None, max_length=50)
    model: str | None = Field(default=None, max_length=120)
    mode: Literal[
        "auto",
        "fast",
        "thinking",
        "research",
        "coding",
        "voice",
        "vision",
        "learning",
        "agent",
        "offline",
    ] = "auto"
    language: Literal["auto", "en", "te", "te-en", "te-roman"] | None = None


class ChatResponse(BaseModel):
    conversation_id: int
    user_message: MessageOut
    assistant_message: MessageOut
    provider: str
    model: str
    mode: str = "fast"
    detected_language: str = "en"


class MemoryCreate(BaseModel):
    category: Literal["preference", "project", "personal", "fact"] = "fact"
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=15)


class MemoryUpdate(BaseModel):
    category: Literal["preference", "project", "personal", "fact"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    tags: list[str] | None = Field(default=None, max_length=15)


class MemoryOut(BaseModel):
    id: int
    category: str
    title: str
    content: str
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class ToolExecuteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    params: dict[str, Any] = Field(default_factory=dict)
    confirmed: bool = False


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    resource: str
    action: str
    status: str
    details: str
    created_at: datetime


class VoiceSpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice: str | None = None
