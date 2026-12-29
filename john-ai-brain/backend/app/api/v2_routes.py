"""JOHN AI Brain 2.0 REST API routes (mounted under /api/v1)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.agents.base import AgentContext
from app.agents.orchestrator import agent_orchestrator
from app.brain.master import master_brain
from app.knowledge.engine import knowledge_engine
from app.language.bilingual import (
    LanguageCode,
    bilingual_system_instruction,
    detect_language,
    language_store,
)
from app.learning.engine import learning_engine
from app.models.base import ModelAdapterError
from app.models.cloud_adapters import list_cloud_providers
from app.models.manager import model_manager
from app.models.router import model_router
from app.network.agent_hub import ALLOWED_UPDATE_DOMAINS
from app.network.scheduler import update_scheduler
from app.network.updater import update_manager
from app.security.audit import log_audit
from app.security.session import verify_local_session
from app.training.manager import training_manager

router = APIRouter(prefix="/api/v1", tags=["brain-v2"])


# --- Schemas ---

class OrchestrateRequest(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    privacy_level: Literal["local_only", "cloud_allowed"] = "local_only"
    invoke_model: bool = True


class AgentRunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class LanguagePreferenceRequest(BaseModel):
    preferred_language: LanguageCode


class LanguageCorrectionRequest(BaseModel):
    language: LanguageCode
    original_text: str = Field(min_length=1, max_length=2000)
    corrected_text: str = Field(min_length=1, max_length=2000)
    reason: str = Field(default="", max_length=400)
    approved: bool = True


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    target_language: LanguageCode


class UpdateRefreshRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    title: str | None = Field(default=None, max_length=200)
    stale_after_days: int = Field(default=14, ge=1, le=365)


class SchedulerSourcesRequest(BaseModel):
    urls: list[str] = Field(default_factory=list, max_length=20)


class EmbeddingStoreRequest(BaseModel):
    chunk_id: str = Field(min_length=1, max_length=64)
    model: str = Field(default="nomic-embed-text", max_length=120)
    vector: list[float] = Field(min_length=1, max_length=4096)


class VectorSearchRequest(BaseModel):
    query_vector: list[float] = Field(min_length=1, max_length=4096)
    limit: int = Field(default=5, ge=1, le=25)


class DatasetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    languages: str = Field(default="en,te", max_length=60)
    description: str = Field(default="", max_length=400)
    consented: bool = True


class DatasetSampleRequest(BaseModel):
    language: LanguageCode = "en"
    prompt: str = Field(min_length=1, max_length=4000)
    completion: str = Field(min_length=1, max_length=8000)
    approved: bool = True


class ModelVersionCreateRequest(BaseModel):
    version_tag: str = Field(min_length=1, max_length=60)
    base_model: str = Field(min_length=1, max_length=120)
    dataset_id: str | None = None
    adapter_path: str | None = None
    eval_score: float | None = Field(default=None, ge=0.0, le=1.0)
    notes: str = Field(default="", max_length=400)


# --- Master Brain ---

@router.get("/brain/status", dependencies=[Depends(verify_local_session)])
def brain_status() -> dict:
    base = master_brain.live_status()
    base["updates"] = {
        **base["updates"],
        "scheduled_sources": update_scheduler.sources,
    }
    return {
        **base,
        "cloud_providers": list_cloud_providers(),
    }


@router.get("/models/cloud", dependencies=[Depends(verify_local_session)])
def cloud_models_status() -> dict:
    return {"providers": list_cloud_providers()}


@router.post("/brain/orchestrate", dependencies=[Depends(verify_local_session)])
async def brain_orchestrate(payload: OrchestrateRequest) -> dict:
    return await master_brain.orchestrate(
        payload.message,
        privacy_level=payload.privacy_level,
        invoke_model=payload.invoke_model,
    )


# --- Multi-Agent System ---

@router.get("/agents", dependencies=[Depends(verify_local_session)])
def list_agents() -> dict:
    return {
        "count": len(agent_orchestrator.list_agents()),
        "agents": agent_orchestrator.list_agents(),
        "metrics": agent_orchestrator.agent_metrics(),
    }


@router.get("/agents/runs", dependencies=[Depends(verify_local_session)])
def get_agent_runs(
    limit: int = Query(default=40, ge=1, le=200),
    agent_name: str | None = Query(default=None, max_length=40),
) -> dict:
    return {"runs": agent_orchestrator.recent_runs(limit=limit, agent_name=agent_name)}


@router.post("/agents/{agent_name}/run", dependencies=[Depends(verify_local_session)])
async def run_named_agent(agent_name: str, payload: AgentRunRequest) -> dict:
    try:
        out, run_id = await agent_orchestrator.run_agent(
            agent_name,
            AgentContext(message=payload.message, metadata=payload.metadata),
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return {
        "run_id": run_id,
        "agent_name": out.agent_name,
        "status": out.status,
        "summary": out.summary,
        "latency_ms": out.latency_ms,
        "data": out.data,
        "error": out.error,
    }


# --- Language Intelligence Upgrades ---

@router.get("/language/preference", dependencies=[Depends(verify_local_session)])
def get_language_preference() -> dict:
    return {"preferred_language": language_store.get_preference()}


@router.put("/language/preference", dependencies=[Depends(verify_local_session)])
def set_language_preference(payload: LanguagePreferenceRequest) -> dict:
    return language_store.set_preference(payload.preferred_language)


@router.get("/language/corrections", dependencies=[Depends(verify_local_session)])
def list_language_corrections(language: str | None = Query(default=None, max_length=16)) -> dict:
    return {"corrections": language_store.list_corrections(language=language)}


@router.post("/language/corrections", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def add_language_correction(payload: LanguageCorrectionRequest) -> dict:
    try:
        return language_store.add_correction(
            language=payload.language,
            original_text=payload.original_text,
            corrected_text=payload.corrected_text,
            reason=payload.reason,
            approved=payload.approved,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/language/corrections/{correction_id}", dependencies=[Depends(verify_local_session)])
def delete_language_correction(correction_id: str) -> dict:
    if not language_store.delete_correction(correction_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Correction not found.")
    return {"deleted": True, "id": correction_id}


@router.post("/language/translate", dependencies=[Depends(verify_local_session)])
async def translate_text(payload: TranslateRequest) -> dict:
    src = detect_language(payload.text)
    glossary_hits = language_store.lookup_in_text(payload.text)
    decision = model_router.route(task_type="reasoning", privacy_level="local_only")
    prompt = (
        f"Translate the following text accurately into {payload.target_language}. "
        f"{bilingual_system_instruction(payload.target_language)}\n"
        + (
            "Approved glossary terms:\n" + "\n".join(f"- {g['term']} => {g['translation']}" for g in glossary_hits) + "\n"
            if glossary_hits
            else ""
        )
        + f"Source text:\n{payload.text}"
    )
    try:
        res = await model_manager.chat(decision.model, [{"role": "user", "content": prompt}])
        return {
            "source_language": src["language"],
            "target_language": payload.target_language,
            "translation": res.content,
            "model": res.model,
            "glossary_applied": len(glossary_hits),
        }
    except ModelAdapterError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Local translation model unavailable (Ollama unreachable): {exc}",
        )


# --- Brain Update Manager ---

@router.get("/updates/status", dependencies=[Depends(verify_local_session)])
def updates_status() -> dict:
    return {
        **update_manager.status(),
        "scheduled_sources": update_scheduler.sources,
        "scheduler_interval_seconds": update_scheduler.interval_seconds,
    }


@router.put("/updates/sources", dependencies=[Depends(verify_local_session)])
def configure_update_sources(payload: SchedulerSourcesRequest) -> dict:
    from urllib.parse import urlparse

    validated: list[str] = []
    for raw in payload.urls:
        parsed = urlparse(raw.strip())
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in ALLOWED_UPDATE_DOMAINS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"URL '{raw}' rejected. Only HTTPS URLs on {sorted(ALLOWED_UPDATE_DOMAINS)} are permitted.",
            )
        validated.append(raw.strip())
    sources = update_scheduler.configure_sources(validated)
    log_audit("updates", "configure_sources", "success", f"count={len(sources)}")
    return {"scheduled_sources": sources}


@router.post("/updates/pause", dependencies=[Depends(verify_local_session)])
def updates_pause() -> dict:
    res = update_manager.set_paused(True)
    log_audit("updates", "pause", "success", "Brain Update Manager paused.")
    return res


@router.post("/updates/resume", dependencies=[Depends(verify_local_session)])
def updates_resume() -> dict:
    res = update_manager.set_paused(False)
    log_audit("updates", "resume", "success", "Brain Update Manager resumed.")
    return res


@router.post("/updates/refresh", dependencies=[Depends(verify_local_session)])
async def updates_refresh(payload: UpdateRefreshRequest) -> dict:
    try:
        res = await update_manager.refresh_source(
            payload.url,
            title=payload.title,
            stale_after_days=payload.stale_after_days,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    log_audit("updates", "refresh", "success", f"url={payload.url}")
    return res


@router.get("/updates/history", dependencies=[Depends(verify_local_session)])
def updates_history(limit: int = Query(default=30, ge=1, le=200)) -> dict:
    return {"updates": update_manager.history(limit=limit)}


@router.get("/updates/summary", dependencies=[Depends(verify_local_session)])
def updates_summary(window: Literal["daily", "weekly"] = Query(default="daily")) -> dict:
    return update_manager.summary(window=window)


# --- Knowledge Base Documents & Vector Search ---

@router.get("/knowledge/documents", dependencies=[Depends(verify_local_session)])
def list_kb_documents() -> dict:
    return {"stats": knowledge_engine.stats(), "documents": knowledge_engine.list_documents()}


@router.delete("/knowledge/documents/{document_id}", dependencies=[Depends(verify_local_session)])
def delete_kb_document(document_id: str) -> dict:
    if not knowledge_engine.delete_document(document_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    log_audit("knowledge", "delete_document", "success", f"document_id={document_id}")
    return {"deleted": True, "id": document_id}


@router.post("/knowledge/embeddings", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def store_kb_embedding(payload: EmbeddingStoreRequest) -> dict:
    try:
        return knowledge_engine.store_embedding(
            chunk_id=payload.chunk_id,
            model=payload.model,
            vector=payload.vector,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/knowledge/embeddings/search", dependencies=[Depends(verify_local_session)])
def vector_search_kb(payload: VectorSearchRequest) -> dict:
    hits = knowledge_engine.vector_search(payload.query_vector, limit=payload.limit)
    return {"count": len(hits), "results": hits}


# --- Continuous Learning Gaps & History ---

@router.get("/learning/gaps", dependencies=[Depends(verify_local_session)])
def get_learning_gaps(status_filter: str | None = Query(default=None, alias="status", max_length=24)) -> dict:
    return {"gaps": learning_engine.list_knowledge_gaps(status=status_filter)}


@router.post("/learning/gaps/{gap_id}/resolve", dependencies=[Depends(verify_local_session)])
def resolve_learning_gap(gap_id: str) -> dict:
    if not learning_engine.resolve_gap(gap_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found.")
    return {"resolved": True, "id": gap_id}


@router.get("/learning/history", dependencies=[Depends(verify_local_session)])
def get_learning_history(limit: int = Query(default=40, ge=1, le=200)) -> dict:
    return {"feedback": learning_engine.feedback_history(limit=limit)}


# --- Controlled Model Training Registry (No Fake Training) ---

@router.get("/training/datasets", dependencies=[Depends(verify_local_session)])
def list_datasets() -> dict:
    return {"datasets": training_manager.list_datasets()}


@router.post("/training/datasets", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def create_dataset(payload: DatasetCreateRequest) -> dict:
    try:
        ds = training_manager.create_dataset(
            name=payload.name,
            languages=payload.languages,
            description=payload.description,
            consented=payload.consented,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    log_audit("training", "create_dataset", "success", f"dataset_id={ds['id']}")
    return ds


@router.delete("/training/datasets/{dataset_id}", dependencies=[Depends(verify_local_session)])
def delete_dataset(dataset_id: str) -> dict:
    if not training_manager.delete_dataset(dataset_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    log_audit("training", "delete_dataset", "success", f"dataset_id={dataset_id}")
    return {"deleted": True, "id": dataset_id}


@router.post("/training/datasets/{dataset_id}/samples", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def add_dataset_sample(dataset_id: str, payload: DatasetSampleRequest) -> dict:
    try:
        return training_manager.add_sample(
            dataset_id,
            language=payload.language,
            prompt=payload.prompt,
            completion=payload.completion,
            approved=payload.approved,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/training/datasets/{dataset_id}/export", dependencies=[Depends(verify_local_session)])
def export_dataset_jsonl(dataset_id: str) -> dict:
    return training_manager.export_dataset_jsonl(dataset_id)


@router.get("/training/qlora-config", dependencies=[Depends(verify_local_session)])
def get_qlora_config(base_model: str = Query(default="Qwen/Qwen3-4B", max_length=120)) -> dict:
    return training_manager.generate_qlora_config(base_model=base_model)


@router.get("/training/models", dependencies=[Depends(verify_local_session)])
def list_model_versions() -> dict:
    return {"models": training_manager.list_model_versions()}


@router.post("/training/models", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_local_session)])
def register_model_version(payload: ModelVersionCreateRequest) -> dict:
    try:
        return training_manager.register_model_version(
            version_tag=payload.version_tag,
            base_model=payload.base_model,
            dataset_id=payload.dataset_id,
            adapter_path=payload.adapter_path,
            eval_score=payload.eval_score,
            notes=payload.notes,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/training/models/{model_id}/approve", dependencies=[Depends(verify_local_session)])
def approve_model(model_id: str) -> dict:
    try:
        res = training_manager.approve_model_version(model_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    log_audit("training", "approve_model", "success", f"model_id={model_id}")
    return res


@router.post("/training/models/{model_id}/deploy", dependencies=[Depends(verify_local_session)])
def deploy_model(model_id: str) -> dict:
    try:
        res = training_manager.deploy_model_version(model_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    log_audit("training", "deploy_model", "success", f"model_id={model_id}")
    return res


@router.post("/training/models/{model_id}/rollback", dependencies=[Depends(verify_local_session)])
def rollback_model(model_id: str) -> dict:
    try:
        res = training_manager.rollback_to_version(model_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    log_audit("training", "rollback_model", "success", f"model_id={model_id}")
    return res
