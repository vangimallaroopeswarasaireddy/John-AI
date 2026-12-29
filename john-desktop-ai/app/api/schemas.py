"""Pydantic schemas for john Desktop AI Phase 1 API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["online"]
    app_name: str
    version: str
    environment: str
    read_only_mode: bool
    ollama_reachable: bool
    ollama_url: str
    configured_vision_model: str
    configured_reasoning_model: str
    context_length: int


class ModelSelectRequest(BaseModel):
    role: Literal["vision", "reasoning"]
    model: str = Field(min_length=1, max_length=120)


class ModelsResponse(BaseModel):
    ollama_reachable: bool
    ollama_version: str | None
    ollama_url: str
    installed_models: list[str]
    active_vision_model: str
    active_reasoning_model: str
    active_loaded_model: str | None = None
    context_length: int
    sequential_loading_only: bool = True
    last_switch_note: str | None = None
    error: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    system_prompt: str | None = Field(default=None, max_length=2000)
    model: str | None = Field(default=None, max_length=120)


class ChatResponse(BaseModel):
    model: str
    response: str


class PlanRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)
    model: str | None = Field(default=None, max_length=120)


class VisionAnalyzeRequest(BaseModel):
    image_base64: str = Field(min_length=8, max_length=15_000_000)
    prompt: str = Field(
        default="Describe what is visible on this Windows desktop screenshot, including open windows and key UI elements.",
        min_length=1,
        max_length=1000,
    )
    model: str | None = Field(default=None, max_length=120)


class ModelPullRequest(BaseModel):
    model: str = Field(min_length=1, max_length=120)


class OCRRequest(BaseModel):
    image_base64: str = Field(min_length=8, max_length=15_000_000)


class OpenAppRequest(BaseModel):
    app_id: str = Field(min_length=1, max_length=64)


class ApprovalRequest(BaseModel):
    plan_hash: str = Field(min_length=64, max_length=64)
    ttl_seconds: int = Field(default=300, ge=10, le=900)


class EmergencyStopRequest(BaseModel):
    active: bool


class TaskCreateRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)
    plan: dict[str, Any] | None = None


class ExecuteTaskRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=64)
    approval_token: str = Field(min_length=16, max_length=256)


class MemoryCreateRequest(BaseModel):
    category: Literal["preference", "project", "instruction", "fact"] = "preference"
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=4000)


class SystemResponse(BaseModel):
    system: dict[str, Any]
    read_only_mode: bool
