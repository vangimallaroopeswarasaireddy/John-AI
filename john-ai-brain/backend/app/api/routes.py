"""Phase 1 & Phase 2 REST API routes for john AI Brain."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.brain.orchestrator import brain_orchestrator
from app.config import get_settings
from app.database.sqlite import REQUIRED_TABLES, connect_db, init_schema, list_tables
from app.knowledge.engine import knowledge_engine
from app.language.bilingual import (
    LanguageCode,
    bilingual_system_instruction,
    detect_language,
    language_store,
)
from app.learning.engine import learning_engine
from app.memory.engine import MemoryType, memory_engine
from app.network.agent_hub import ALLOWED_UPDATE_DOMAINS, agent_hub
from app.models.base import ModelAdapterError
from app.models.manager import model_manager
from app.models.router import PrivacyLevel, TaskType, model_router
from app.security.approvals import (
    approve_request,
    consume_approval_token,
    create_approval_request,
    list_pending_approvals,
    reject_request,
)
from app.security.audit import list_audit_logs, log_audit
from app.security.policy import policy_engine
from app.security.session import verify_local_session
from app.services.system_info import collect_system_info
from app.tools.registry import APPROVED_WINDOWS_APPS, tool_registry
from app.vision.engine import analyze_screenshot, run_ocr, vision_capabilities
from app.voice.engine import voice_engine

router = APIRouter(prefix="/api/v1", tags=["brain"])


class ModelSelectRequest(BaseModel):
    role: Literal["reasoning", "coding", "vision", "embedding"]
    model: str = Field(min_length=1, max_length=120)


class RoutePreviewRequest(BaseModel):
    task_type: TaskType = "reasoning"
    privacy_level: PrivacyLevel = "local_only"
    prefer_cloud: bool = False


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None
    task_type: TaskType = "reasoning"
    privacy_level: PrivacyLevel = "local_only"


class TaskCreateRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)


class MemoryCreateRequest(BaseModel):
    memory_type: MemoryType = "preference"
    content: str = Field(min_length=1, max_length=4000)
    source_type: str = Field(default="user", max_length=40)
    source_ref: str = Field(default="manual", max_length=200)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    consented: bool = True
    expires_at: str | None = None


class MemoryUpdateRequest(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    expires_at: str | None = None


class KnowledgeIndexRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=1, max_length=100_000)
    mime_type: str = Field(default="text/plain", max_length=80)
    chunk_size: int = Field(default=500, ge=100, le=4000)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=5, ge=1, le=25)


class VisionAnalyzeRequest(BaseModel):
    image_base64: str = Field(min_length=8, max_length=15_000_000)
    prompt: str = Field(default="Describe open windows and key UI elements on this screen.", max_length=1000)


class OCRRequest(BaseModel):
    image_base64: str = Field(min_length=8, max_length=15_000_000)


class EmergencyStopRequest(BaseModel):
    active: bool


class ExecuteActionRequest(BaseModel):
    task_id: str = Field(min_length=1, max_length=64)
    plan_hash: str = Field(min_length=64, max_length=64)
    approval_token: str = Field(min_length=16, max_length=256)
    actions: list[dict] = Field(min_length=1, max_length=15)


class LanguageDetectRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class LanguageLearnRequest(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    translation: str = Field(min_length=1, max_length=400)
    source_lang: LanguageCode = "en"
    target_lang: LanguageCode = "te"
    notes: str = Field(default="", max_length=400)


class FeedbackRequest(BaseModel):
    target_type: str = Field(default="chat", max_length=40)
    target_id: str = Field(min_length=1, max_length=120)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class RegisterAgentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    endpoint_url: str = Field(min_length=8, max_length=300)
    capabilities: str = Field(default="read_only_qa", max_length=200)


class NetworkUpdateRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    title: str | None = Field(default=None, max_length=200)


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "online",
        "service": settings.app_name,
        "version": "2.0.0",
        "environment": settings.app_env,
        "read_only_mode": settings.read_only_mode,
        "cloud_enabled": settings.cloud_enabled,
        "local_auth_configured": bool(settings.brain_api_token.strip()),
        "models": {
            "reasoning": settings.reasoning_model,
            "alt_reasoning": settings.alt_reasoning_model,
            "vision": settings.vision_model,
            "embed": settings.embed_model,
            "context_length": settings.ollama_context_length,
        },
    }


@router.get("/system", dependencies=[Depends(verify_local_session)])
def system() -> dict:
    return {"system": collect_system_info()}


@router.get("/database/tables", dependencies=[Depends(verify_local_session)])
def database_tables() -> dict:
    from app.database.migrations import apply_v2_migrations, get_schema_version

    settings = get_settings()
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        version = apply_v2_migrations(conn)
        tables = list_tables(conn)
    finally:
        conn.close()
    return {
        "schema_version": version,
        "expected_count": len(REQUIRED_TABLES),
        "actual_count": len(tables),
        "tables": tables,
    }


@router.get("/models", dependencies=[Depends(verify_local_session)])
async def list_models() -> dict:
    return await model_manager.status()


@router.post("/models/select", dependencies=[Depends(verify_local_session)])
def select_model(payload: ModelSelectRequest) -> dict:
    try:
        selected = model_manager.select_model(payload.role, payload.model)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"role": payload.role, "selected_model": selected}


@router.post("/models/unload", dependencies=[Depends(verify_local_session)])
async def unload_model() -> dict:
    return await model_manager.unload_active()


@router.post("/models/route", dependencies=[Depends(verify_local_session)])
def preview_route(payload: RoutePreviewRequest) -> dict:
    decision = model_router.route(
        task_type=payload.task_type,
        privacy_level=payload.privacy_level,
        prefer_cloud=payload.prefer_cloud,
    )
    return asdict(decision)


@router.post("/chat", dependencies=[Depends(verify_local_session)])
async def chat(payload: ChatRequest) -> dict:
    decision = model_router.route(
        task_type=payload.task_type,
        privacy_level=payload.privacy_level,
    )
    try:
        model_res = await model_manager.chat(
            decision.model,
            [{"role": "user", "content": payload.message.strip()}],
        )
    except ModelAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    # Persist conversation & messages in SQLite
    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()
    conv_id = payload.conversation_id or uuid.uuid4().hex
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        conn.execute(
            "INSERT OR IGNORE INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (conv_id, payload.message.strip()[:60], now, now),
        )
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, conv_id, "user", payload.message.strip(), None, now),
        )
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, conv_id, "assistant", model_res.content, model_res.model, now),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        conn.commit()
    finally:
        conn.close()

    return {
        "conversation_id": conv_id,
        "provider": model_res.provider,
        "model": model_res.model,
        "latency_ms": model_res.latency_ms,
        "response": model_res.content,
        "routing_reason": decision.reason,
    }


@router.post("/tasks", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def create_task(payload: TaskCreateRequest) -> dict:
    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()
    task_id = uuid.uuid4().hex[:12]
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        conn.execute(
            "INSERT INTO tasks (id, instruction, status, plan_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (task_id, payload.instruction.strip(), "created", None, now, now),
        )
        conn.commit()
    finally:
        conn.close()
    intent = brain_orchestrator.analyze_intent(payload.instruction)
    return {
        "id": task_id,
        "instruction": payload.instruction.strip(),
        "status": "created",
        "detected_intent": intent.intent,
        "created_at": now,
    }


@router.get("/tasks", dependencies=[Depends(verify_local_session)])
def list_tasks() -> dict:
    settings = get_settings()
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        rows = conn.execute(
            "SELECT id, instruction, status, plan_hash, created_at, updated_at FROM tasks ORDER BY created_at DESC"
        ).fetchall()
    finally:
        conn.close()
    return {"tasks": [dict(r) for r in rows]}


@router.get("/tasks/{task_id}", dependencies=[Depends(verify_local_session)])
def get_task(task_id: str) -> dict:
    settings = get_settings()
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
        steps = conn.execute(
            "SELECT * FROM task_steps WHERE task_id = ? ORDER BY step_number ASC",
            (task_id,),
        ).fetchall()
    finally:
        conn.close()
    return {**dict(task), "steps": [dict(s) for s in steps]}


@router.post("/tasks/{task_id}/plan", dependencies=[Depends(verify_local_session)])
async def plan_task(task_id: str) -> dict:
    settings = get_settings()
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    finally:
        conn.close()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

    try:
        plan = await brain_orchestrator.plan_task(str(task["instruction"]))
    except ModelAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    now = datetime.now(timezone.utc).isoformat()
    conn = connect_db(settings.sqlite_path)
    try:
        conn.execute("DELETE FROM task_steps WHERE task_id = ?", (task_id,))
        for step in plan.steps:
            conn.execute(
                "INSERT INTO task_steps (id, task_id, step_number, description, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, task_id, step.step, step.description, "pending_approval", now),
            )
        conn.execute(
            "UPDATE tasks SET status = ?, plan_hash = ?, updated_at = ? WHERE id = ?",
            ("planned", plan.plan_hash, now, task_id),
        )
        conn.commit()
    finally:
        conn.close()
    approval = create_approval_request(task_id, plan.plan_hash)
    log_audit("task", "plan", "success", f"task_id={task_id} approval_id={approval['id']}")
    return {"task_id": task_id, "status": "planned", "approval_id": approval["id"], "plan": plan.model_dump(mode="json")}


@router.post("/tasks/{task_id}/cancel", dependencies=[Depends(verify_local_session)])
def cancel_task(task_id: str) -> dict:
    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        cur = conn.execute(
            "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
            ("cancelled", now, task_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    finally:
        conn.close()
    return {"id": task_id, "status": "cancelled"}


@router.get("/memory", dependencies=[Depends(verify_local_session)])
def list_memories(
    q: str | None = Query(default=None, max_length=200),
    memory_type: str | None = Query(default=None, max_length=40),
    include_expired: bool = Query(default=False),
) -> dict:
    items = memory_engine.list_memories(
        query=q,
        memory_type=memory_type,
        include_expired=include_expired,
    )
    return {"memories": items}


@router.post("/memory", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def save_memory(payload: MemoryCreateRequest) -> dict:
    try:
        return memory_engine.save(
            memory_type=payload.memory_type,
            content=payload.content,
            source_type=payload.source_type,
            source_ref=payload.source_ref,
            confidence=payload.confidence,
            consented=payload.consented,
            expires_at=payload.expires_at,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.patch("/memory/{memory_id}", dependencies=[Depends(verify_local_session)])
def edit_memory(memory_id: str, payload: MemoryUpdateRequest) -> dict:
    try:
        updated = memory_engine.update(
            memory_id,
            content=payload.content,
            expires_at=payload.expires_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    return updated


@router.delete("/memory/{memory_id}", dependencies=[Depends(verify_local_session)])
def delete_memory(memory_id: str) -> dict:
    if not memory_engine.delete(memory_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    return {"deleted": True, "id": memory_id}


@router.post("/knowledge/index", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def knowledge_index(payload: KnowledgeIndexRequest) -> dict:
    try:
        return knowledge_engine.index_document(
            title=payload.title,
            path=payload.path,
            content=payload.content,
            mime_type=payload.mime_type,
            chunk_size=payload.chunk_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/knowledge/search", dependencies=[Depends(verify_local_session)])
def knowledge_search(payload: KnowledgeSearchRequest) -> dict:
    results = knowledge_engine.search(payload.query, limit=payload.limit)
    return {"query": payload.query, "count": len(results), "results": results}


@router.get("/vision/status", dependencies=[Depends(verify_local_session)])
def vision_status() -> dict:
    return {"capabilities": vision_capabilities()}


@router.post("/vision/analyze", dependencies=[Depends(verify_local_session)])
async def vision_analyze(payload: VisionAnalyzeRequest) -> dict:
    try:
        return await analyze_screenshot(payload.image_base64, payload.prompt)
    except ModelAdapterError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/vision/ocr", dependencies=[Depends(verify_local_session)])
def vision_ocr(payload: OCRRequest) -> dict:
    return run_ocr(payload.image_base64)


@router.get("/voice/status", dependencies=[Depends(verify_local_session)])
def voice_status() -> dict:
    return voice_engine.status()


@router.post("/voice/mute", dependencies=[Depends(verify_local_session)])
def voice_mute(muted: bool = Query(default=True)) -> dict:
    return voice_engine.set_mute(muted)


@router.post("/voice/interrupt", dependencies=[Depends(verify_local_session)])
def voice_interrupt() -> dict:
    return voice_engine.interrupt()


@router.get("/approvals", dependencies=[Depends(verify_local_session)])
def get_approvals() -> dict:
    return {"approvals": list_pending_approvals()}


@router.post("/approvals/{approval_id}/approve", dependencies=[Depends(verify_local_session)])
def approve(approval_id: str) -> dict:
    ok, msg, token = approve_request(approval_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    log_audit("approval", "approve", "success", f"approval_id={approval_id}")
    return {"id": approval_id, "status": "approved", "approval_token": token}


@router.post("/approvals/{approval_id}/reject", dependencies=[Depends(verify_local_session)])
def reject(approval_id: str) -> dict:
    ok, msg = reject_request(approval_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    log_audit("approval", "reject", "success", f"approval_id={approval_id}")
    return {"id": approval_id, "status": "rejected"}


@router.post("/actions/stop", dependencies=[Depends(verify_local_session)])
def emergency_stop(payload: EmergencyStopRequest) -> dict:
    active = policy_engine.set_emergency_stop(payload.active)
    log_audit("security", "emergency_stop", "success", f"active={active}")
    return {"emergency_stop_active": active}


@router.get("/audit", dependencies=[Depends(verify_local_session)])
def get_audit(limit: int = Query(default=50, ge=1, le=200)) -> dict:
    return {"events": list_audit_logs(limit=limit)}


@router.get("/tools", dependencies=[Depends(verify_local_session)])
def list_tools() -> dict:
    return {
        "tools": tool_registry.list_specs(),
        "approved_windows_apps": sorted(APPROVED_WINDOWS_APPS.keys()),
    }


@router.post("/actions/execute", dependencies=[Depends(verify_local_session)])
def execute_approved_actions(payload: ExecuteActionRequest) -> dict:
    if policy_engine.emergency_stop_active:
        log_audit("execute", "blocked", "denied", f"task_id={payload.task_id} emergency_stop=true")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Global emergency stop is active.",
        )

    ok, msg = consume_approval_token(payload.approval_token, payload.plan_hash)
    if not ok:
        log_audit("execute", "approval_failed", "denied", f"task_id={payload.task_id} reason={msg}")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)

    results = []
    for item in payload.actions:
        name = str(item.get("action_type", ""))
        params = dict(item.get("params") or {})
        try:
            res = tool_registry.execute(name, params)
            results.append({"action_type": name, "status": "ok", "result": res})
        except Exception as exc:
            log_audit("execute", name, "error", f"task_id={payload.task_id} err={exc}")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    now = datetime.now(timezone.utc).isoformat()
    conn = connect_db(get_settings().sqlite_path)
    try:
        conn.execute(
            "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
            ("completed", now, payload.task_id),
        )
        conn.commit()
    finally:
        conn.close()

    log_audit("execute", "run_actions", "success", f"task_id={payload.task_id} steps={len(results)}")
    return {"task_id": payload.task_id, "status": "completed", "results": results}


@router.post("/language/detect", dependencies=[Depends(verify_local_session)])
def language_detect(payload: LanguageDetectRequest) -> dict:
    detected = detect_language(payload.text)
    return {
        **detected,
        "system_instruction": bilingual_system_instruction(detected["language"]),
    }


@router.post("/language/learn", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def language_learn(payload: LanguageLearnRequest) -> dict:
    try:
        return language_store.learn_term(
            term=payload.term,
            translation=payload.translation,
            source_lang=payload.source_lang,
            target_lang=payload.target_lang,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/language/terms", dependencies=[Depends(verify_local_session)])
def language_terms(
    q: str | None = Query(default=None, max_length=200),
    language: str | None = Query(default=None, max_length=10),
) -> dict:
    return {"terms": language_store.list_terms(query=q, language=language)}


@router.post("/learning/feedback", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def record_feedback(payload: FeedbackRequest) -> dict:
    try:
        return learning_engine.record_feedback(
            target_type=payload.target_type,
            target_id=payload.target_id,
            rating=payload.rating,
            comment=payload.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/learning/metrics", dependencies=[Depends(verify_local_session)])
def learning_metrics() -> dict:
    return learning_engine.metrics()


@router.get("/learning/export-dataset", dependencies=[Depends(verify_local_session)])
def export_dataset() -> dict:
    jsonl = learning_engine.export_training_jsonl()
    lines = [ln for ln in jsonl.splitlines() if ln.strip()]
    return {"format": "jsonl", "sample_count": len(lines), "dataset_jsonl": jsonl}


@router.get("/network/agents", dependencies=[Depends(verify_local_session)])
def list_network_agents() -> dict:
    return {
        "internet_updates_enabled": get_settings().internet_updates_enabled,
        "allowed_update_domains": sorted(ALLOWED_UPDATE_DOMAINS),
        "agents": agent_hub.list_agents(),
    }


@router.post("/network/agents/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def register_network_agent(payload: RegisterAgentRequest) -> dict:
    try:
        return agent_hub.register_agent(
            name=payload.name,
            endpoint_url=payload.endpoint_url,
            capabilities=payload.capabilities,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))


@router.post("/network/update", dependencies=[Depends(verify_local_session)])
async def network_update(payload: NetworkUpdateRequest) -> dict:
    try:
        res = await agent_hub.fetch_and_index_update(payload.url, title=payload.title)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    log_audit("network", "knowledge_update", "success", f"url={payload.url}")
    return res
