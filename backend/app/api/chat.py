"""Conversations, chat, streaming SSE chat, and AI providers routes."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai_providers.base import ProviderError
from app.ai_providers.registry import get_provider, list_provider_info
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
    MessageOut,
)
from app.assistant.orchestrator import orchestrator
from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.auth.rate_limit import limit_api
from app.auth.security import decode_access_token
from app.database.models import Conversation, Message, User, UserPreference
from app.database.session import get_db
from fastapi import Header

router = APIRouter(tags=["chat"])


def _derive_title(text: str) -> str:
    clean = " ".join(text.strip().split())
    if not clean:
        return "New Session"
    return clean[:52] + ("..." if len(clean) > 52 else "")


def _get_or_create_conversation(
    db: Session,
    user: User,
    conversation_id: int | None,
    first_message: str,
    provider_id: str | None,
    model: str | None,
) -> Conversation:
    if conversation_id is not None:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == conversation_id, Conversation.user_id == user.id)
            .first()
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        return conv

    selected_provider_id = (provider_id or "local_status").lower().strip()
    provider = get_provider(selected_provider_id)
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown provider '{selected_provider_id}'.",
        )

    conv = Conversation(
        user_id=user.id,
        title=_derive_title(first_message),
        provider=provider.provider_id,
        model=model or provider.default_model(),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


class ProviderTestRequest(BaseModel):
    model: str | None = None


class ProviderToggleRequest(BaseModel):
    enabled: bool


def _get_disabled_providers(db: Session, user_id: int | None) -> set[str]:
    if user_id is None:
        return set()
    row = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user_id, UserPreference.key == "disabled_providers")
        .first()
    )
    if not row:
        return set()
    try:
        items = json.loads(row.value)
        return {str(x).lower().strip() for x in items if isinstance(x, str)}
    except Exception:
        return set()


def _set_disabled_providers(db: Session, user_id: int, disabled: set[str]) -> None:
    value = json.dumps(sorted(disabled))
    row = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user_id, UserPreference.key == "disabled_providers")
        .first()
    )
    if row is None:
        db.add(UserPreference(user_id=user_id, key="disabled_providers", value=value))
    else:
        row.value = value
        row.updated_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/providers")
def get_providers(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> list[dict]:
    user_id: int | None = None
    if authorization and authorization.startswith("Bearer "):
        payload = decode_access_token(authorization.removeprefix("Bearer ").strip())
        if payload and str(payload.get("sub", "")).isdigit():
            user_id = int(payload["sub"])
    disabled = _get_disabled_providers(db, user_id)
    return [asdict(info) for info in list_provider_info(disabled_ids=disabled)]


@router.post("/providers/{provider_id}/toggle")
def toggle_provider(
    provider_id: str,
    payload: ProviderToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    provider = get_provider(provider_id)
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown provider '{provider_id}'.",
        )
    if provider.provider_id == "local_status" and not payload.enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local Diagnostics fallback cannot be disabled.",
        )

    disabled = _get_disabled_providers(db, current_user.id)
    if payload.enabled:
        disabled.discard(provider.provider_id)
    else:
        disabled.add(provider.provider_id)
    _set_disabled_providers(db, current_user.id, disabled)

    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="provider",
        resource=provider.provider_id,
        action="toggle",
        status="success",
        details=f"enabled={payload.enabled}",
    )
    return asdict(provider.info(enabled=payload.enabled))


@router.post("/providers/{provider_id}/test")
async def test_provider(
    provider_id: str,
    payload: ProviderTestRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(limit_api),
) -> dict:
    provider = get_provider(provider_id)
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown provider '{provider_id}'.",
        )
    disabled = _get_disabled_providers(db, current_user.id)
    result = await provider.test_connection(
        model=payload.model if payload else None,
        enabled=provider.provider_id not in disabled,
    )
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="provider",
        resource=provider.provider_id,
        action="test_connection",
        status="success" if result.ok else "error",
        details=f"model={result.model} status={result.status} latency_ms={result.latency_ms}",
    )
    return asdict(result)


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationSummary]:
    rows = (
        db.query(
            Conversation,
            func.count(Message.id).label("msg_count"),
        )
        .outerjoin(Message, Message.conversation_id == Conversation.id)
        .filter(Conversation.user_id == current_user.id)
        .group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        ConversationSummary(
            id=conv.id,
            title=conv.title,
            provider=conv.provider,
            model=conv.model,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=count,
        )
        for conv, count in rows
    ]


@router.post("/conversations", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationSummary:
    provider = get_provider(payload.provider)
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown provider '{payload.provider}'.",
        )
    conv = Conversation(
        user_id=current_user.id,
        title=payload.title.strip(),
        provider=provider.provider_id,
        model=payload.model or provider.default_model(),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationSummary(
        id=conv.id,
        title=conv.title,
        provider=conv.provider,
        model=conv.model,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=0,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetail:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    msgs = [MessageOut.model_validate(m) for m in conv.messages]
    return ConversationDetail(
        id=conv.id,
        title=conv.title,
        provider=conv.provider,
        model=conv.model,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=len(msgs),
        messages=msgs,
    )


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"deleted": True, "id": conversation_id}


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(limit_api),
) -> ChatResponse:
    conv = _get_or_create_conversation(
        db,
        current_user,
        payload.conversation_id,
        payload.message,
        payload.provider,
        payload.model,
    )

    try:
        assistant_text, used_provider, used_model, resolved_mode, detected_lang = (
            await orchestrator.reply(
                db,
                current_user.id,
                conv,
                payload.message.strip(),
                provider_id=payload.provider,
                model=payload.model,
                mode=payload.mode,
                language=payload.language,
            )
        )
    except ProviderError as exc:
        record_audit_event(
            db,
            user_id=current_user.id,
            event_type="chat",
            resource=payload.provider or conv.provider,
            action="generate",
            status="error",
            details=str(exc)[:300],
        )
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=payload.message.strip(),
    )
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=assistant_text,
        provider=used_provider,
        model=used_model,
    )
    db.add(user_msg)
    db.add(assistant_msg)
    if get_provider(used_provider) is not None:
        conv.provider = used_provider
        conv.model = used_model
    conv.updated_at = datetime.now(timezone.utc)
    if conv.title == "New Session":
        conv.title = _derive_title(payload.message)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatResponse(
        conversation_id=conv.id,
        user_message=MessageOut.model_validate(user_msg),
        assistant_message=MessageOut.model_validate(assistant_msg),
        provider=used_provider,
        model=used_model,
        mode=resolved_mode,
        detected_language=detected_lang,
    )


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(limit_api),
) -> StreamingResponse:
    conv = _get_or_create_conversation(
        db,
        current_user,
        payload.conversation_id,
        payload.message,
        payload.provider,
        payload.model,
    )

    try:
        stream_iter, used_provider, used_model, resolved_mode, detected_lang = (
            await orchestrator.stream_reply(
                db,
                current_user.id,
                conv,
                payload.message.strip(),
                provider_id=payload.provider,
                model=payload.model,
                mode=payload.mode,
                language=payload.language,
            )
        )
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=payload.message.strip(),
    )
    db.add(user_msg)
    if get_provider(used_provider) is not None:
        conv.provider = used_provider
        conv.model = used_model
    conv.updated_at = datetime.now(timezone.utc)
    if conv.title == "New Session":
        conv.title = _derive_title(payload.message)
    db.commit()
    db.refresh(user_msg)

    async def event_generator():
        chunks: list[str] = []
        meta = {
            "type": "meta",
            "conversation_id": conv.id,
            "user_message_id": user_msg.id,
            "provider": used_provider,
            "model": used_model,
            "mode": resolved_mode,
            "detected_language": detected_lang,
        }
        yield f"data: {json.dumps(meta)}\n\n"
        try:
            async for chunk in stream_iter:
                chunks.append(chunk)
                yield f"data: {json.dumps({'type': 'delta', 'content': chunk})}\n\n"
            full_text = "".join(chunks)
            assistant_msg = Message(
                conversation_id=conv.id,
                role="assistant",
                content=full_text,
                provider=used_provider,
                model=used_model,
            )
            db.add(assistant_msg)
            conv.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(assistant_msg)
            done = {
                "type": "done",
                "conversation_id": conv.id,
                "assistant_message_id": assistant_msg.id,
                "provider": used_provider,
                "model": used_model,
                "mode": resolved_mode,
                "detected_language": detected_lang,
            }
            yield f"data: {json.dumps(done)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
