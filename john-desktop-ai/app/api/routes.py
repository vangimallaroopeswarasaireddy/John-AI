"""Phase 1 & Phase 2 REST API routes for john Desktop AI."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Query, status

from app.api.schemas import (
    ApprovalRequest,
    ChatRequest,
    ChatResponse,
    EmergencyStopRequest,
    ExecuteTaskRequest,
    HealthResponse,
    MemoryCreateRequest,
    ModelPullRequest,
    ModelSelectRequest,
    ModelsResponse,
    OCRRequest,
    OpenAppRequest,
    PlanRequest,
    SystemResponse,
    TaskCreateRequest,
    VisionAnalyzeRequest,
)
from app.core.task_manager import task_manager
from app.memory.repository import get_memory_repository
from app.automation.applications import (
    ApplicationError,
    launch_approved_application,
    list_approved_applications,
)
from app.security.approvals import approval_store
from app.security.audit import audit_logger
from app.security.policy import ALLOWED_ACTION_TYPES, policy_engine
from app.config import get_settings
from app.core.model_manager import model_manager
from app.core.ollama_client import OllamaError
from app.core.planner import TaskPlan, generate_task_plan
from app.services.speech import speech_service
from app.services.system_monitor import get_system_snapshot
from app.services.tts import tts_service
from app.vision.capture import CaptureError, capture_screenshot
from app.vision.monitor import list_monitors, vision_backend_capabilities
from app.vision.ocr import extract_text_from_base64
from app.vision.perception import analyze_image_base64

router = APIRouter(prefix="/api/v1", tags=["john-desktop"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    state = await model_manager.get_state()
    return HealthResponse(
        status="online",
        app_name=settings.app_name,
        version="0.1.0",
        environment=settings.app_env,
        read_only_mode=settings.read_only_mode,
        ollama_reachable=state.ollama_reachable,
        ollama_url=settings.ollama_url,
        configured_vision_model=state.vision_model,
        configured_reasoning_model=state.reasoning_model,
        context_length=state.context_length,
    )


@router.get("/system", response_model=SystemResponse)
def system_info() -> SystemResponse:
    settings = get_settings()
    return SystemResponse(
        system=get_system_snapshot(),
        read_only_mode=settings.read_only_mode,
    )


@router.get("/models", response_model=ModelsResponse)
async def list_models() -> ModelsResponse:
    settings = get_settings()
    state = await model_manager.get_state()
    return ModelsResponse(
        ollama_reachable=state.ollama_reachable,
        ollama_version=state.ollama_version,
        ollama_url=settings.ollama_url,
        installed_models=state.installed_models,
        active_vision_model=state.vision_model,
        active_reasoning_model=state.reasoning_model,
        active_loaded_model=state.active_loaded_model,
        context_length=state.context_length,
        sequential_loading_only=state.sequential_loading_only,
        last_switch_note=state.last_switch_note,
        error=state.error,
    )


@router.post("/models/select")
def select_model(payload: ModelSelectRequest) -> dict:
    try:
        selected = model_manager.set_role_model(payload.role, payload.model)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {
        "role": payload.role,
        "selected_model": selected,
        "sequential_loading_only": True,
    }


@router.post("/models/unload")
async def unload_active_model() -> dict:
    return await model_manager.unload_active()


@router.post("/models/pull")
async def pull_model(payload: ModelPullRequest) -> dict:
    try:
        return await model_manager.pull_model(payload.model.strip())
    except OllamaError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.post("/chat", response_model=ChatResponse)
async def local_chat(payload: ChatRequest) -> ChatResponse:
    messages = []
    if payload.system_prompt:
        messages.append({"role": "system", "content": payload.system_prompt.strip()})
    messages.append({"role": "user", "content": payload.message.strip()})
    try:
        reply, used_model = await model_manager.chat_with_role(
            "reasoning",
            messages,
            model_override=payload.model,
        )
    except OllamaError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    return ChatResponse(model=used_model, response=reply)


@router.post("/plan", response_model=TaskPlan)
async def create_plan(payload: PlanRequest) -> TaskPlan:
    try:
        return await generate_task_plan(payload.instruction, model_override=payload.model)
    except OllamaError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.post("/vision/analyze")
async def vision_analyze(payload: VisionAnalyzeRequest) -> dict:
    try:
        return await analyze_image_base64(
            payload.image_base64,
            payload.prompt,
            model_override=payload.model,
        )
    except OllamaError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/vision/monitors")
def vision_monitors() -> dict:
    monitors, error = list_monitors()
    return {
        "capabilities": vision_backend_capabilities(),
        "monitors": [asdict(m) for m in monitors],
        "error": error,
    }


@router.get("/screen")
def get_screen(
    monitor: int = Query(default=1, ge=1, le=8),
    max_width: int = Query(default=1280, ge=320, le=3840),
    quality: int = Query(default=80, ge=30, le=95),
) -> dict:
    try:
        shot = capture_screenshot(monitor_index=monitor, max_width=max_width, quality=quality)
    except CaptureError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    return asdict(shot)


@router.post("/vision/ocr")
def vision_ocr(payload: OCRRequest) -> dict:
    result = extract_text_from_base64(payload.image_base64)
    return asdict(result)


@router.get("/applications")
def get_applications() -> dict:
    return {"applications": list_approved_applications()}


@router.post("/applications/open")
def open_application(payload: OpenAppRequest) -> dict:
    settings = get_settings()
    if settings.read_only_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="read_only_mode is active. Disable read_only_mode in .env before launching applications.",
        )
    try:
        return launch_approved_application(payload.app_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ApplicationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/approvals")
def issue_approval(payload: ApprovalRequest) -> dict:
    try:
        token, ttl = approval_store.issue(payload.plan_hash, ttl_seconds=payload.ttl_seconds)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    audit_logger.record("approval", "issue", "success", f"plan_hash={payload.plan_hash[:12]}... ttl={ttl}s")
    return {
        "approval_token": token,
        "plan_hash": payload.plan_hash.lower(),
        "expires_in_seconds": ttl,
    }


@router.post("/actions/stop")
def toggle_emergency_stop(payload: EmergencyStopRequest) -> dict:
    active = policy_engine.set_emergency_stop(payload.active)
    audit_logger.record("security", "emergency_stop", "success", f"active={active}")
    return {"emergency_stop_active": active}


@router.get("/security/status")
def security_status() -> dict:
    settings = get_settings()
    return {
        "read_only_mode": settings.read_only_mode,
        "emergency_stop_active": policy_engine.emergency_stop_active,
        "max_actions_per_task": settings.max_actions_per_task,
        "allowed_action_types": sorted(ALLOWED_ACTION_TYPES),
        "recent_audit_events": audit_logger.recent(25),
    }


@router.post("/tasks")
async def create_task(payload: TaskCreateRequest) -> dict:
    try:
        if payload.plan is not None:
            plan = TaskPlan.model_validate(payload.plan)
        else:
            plan = await generate_task_plan(payload.instruction)
    except OllamaError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid plan: {exc}")

    record = task_manager.create_task(payload.instruction, plan)
    return asdict(record)


@router.get("/tasks")
def list_tasks() -> dict:
    return {"tasks": task_manager.list_tasks()}


@router.get("/tasks/{task_id}")
def get_task(task_id: str) -> dict:
    record = task_manager.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    return asdict(record)


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str) -> dict:
    try:
        record = task_manager.cancel_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return asdict(record)


@router.post("/actions/execute")
def execute_approved_task(payload: ExecuteTaskRequest) -> dict:
    try:
        record = task_manager.execute_task(payload.task_id, payload.approval_token)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return asdict(record)


@router.get("/voice/status")
def voice_status() -> dict:
    return {
        "stt": asdict(speech_service.capabilities()),
        "tts": asdict(tts_service.status()),
    }


@router.post("/voice/mute")
def voice_mute(muted: bool = Query(default=True)) -> dict:
    return speech_service.set_mute(muted)


@router.post("/voice/interrupt")
def voice_interrupt() -> dict:
    return tts_service.interrupt()


@router.get("/memory")
def list_memories(
    q: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=40),
) -> dict:
    repo = get_memory_repository()
    return {"memories": repo.list_memories(query=q, category=category)}


@router.post("/memory", status_code=status.HTTP_201_CREATED)
def create_memory(payload: MemoryCreateRequest) -> dict:
    repo = get_memory_repository()
    try:
        item = repo.create_memory(payload.category, payload.title, payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    audit_logger.record("memory", "create", "success", f"id={item['id']} category={item['category']}")
    return item


@router.delete("/memory/{memory_id}")
def delete_memory(memory_id: int) -> dict:
    repo = get_memory_repository()
    deleted = repo.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    audit_logger.record("memory", "delete", "success", f"id={memory_id}")
    return {"deleted": True, "id": memory_id}
