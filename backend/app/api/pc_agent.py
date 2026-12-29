"""Authenticated bridge router unifying john-pc (:8787) inside the main JOHN AI app (:8000).

Protects all local Dell G15 5530 PC Agent actions behind Google Sign-In + JWT auth.
Never exposes 127.0.0.1:8787 publicly.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal

import httpx
import websockets
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field

from app.audit import record_audit_event
from app.auth.dependencies import get_current_user
from app.auth.security import decode_access_token
from app.database.models import User
from app.database.session import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/pc", tags=["pc-agent"])

PC_AGENT_BASE_URL = "http://127.0.0.1:8787"
PC_AGENT_WS_URL = "ws://127.0.0.1:8787/ws/events"


class PCModeRequest(BaseModel):
    mode: Literal["auto", "offline", "online"]


class PCChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class PCApprovalDecision(BaseModel):
    approved: bool


class PCSpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class PCUpdateRunRequest(BaseModel):
    include_web: bool = True


class PCAutoUpdateToggleRequest(BaseModel):
    enabled: bool


async def _proxy(
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    timeout: float = 90.0,
) -> Any:
    url = f"{PC_AGENT_BASE_URL}{path}"
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            if method == "GET":
                resp = await client.get(url)
            else:
                resp = await client.post(url, json=json_body)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "JOHN PC bridge (127.0.0.1:8787) is offline. "
                "Start it with: cd c:\\VRSR\\john-ai\\john-pc; .\\.venv\\Scripts\\python.exe -m uvicorn api_server:app --host 127.0.0.1 --port 8787"
            ),
        ) from exc

    if resp.status_code >= 400:
        detail = resp.text[:300]
        try:
            detail = str(resp.json().get("detail", detail))
        except Exception:
            pass
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return resp.json()


@router.get("/status")
async def pc_status(current_user: User = Depends(get_current_user)) -> Any:
    _ = current_user
    return await _proxy("GET", "/api/status", timeout=8.0)


@router.post("/mode")
async def pc_set_mode(
    payload: PCModeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    data = await _proxy("POST", "/api/mode", json_body={"mode": payload.mode}, timeout=5.0)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource="router",
        action="set_mode",
        status="success",
        details=f"mode={payload.mode}",
    )
    return data


@router.post("/chat")
async def pc_chat(
    payload: PCChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    data = await _proxy("POST", "/api/chat", json_body={"message": payload.message}, timeout=120.0)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource="hybrid_chat",
        action="chat",
        status="success",
        details=f"backend={data.get('backend')} mode={data.get('mode')}",
    )
    return data


@router.get("/approvals")
async def pc_approvals(current_user: User = Depends(get_current_user)) -> Any:
    _ = current_user
    return await _proxy("GET", "/api/approvals", timeout=5.0)


@router.post("/approvals/{approval_id}")
async def pc_decide_approval(
    approval_id: str,
    payload: PCApprovalDecision,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    data = await _proxy(
        "POST",
        f"/api/approvals/{approval_id}",
        json_body={"approved": payload.approved},
        timeout=5.0,
    )
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource=f"approval:{approval_id}",
        action="decide",
        status="success",
        details=f"approved={payload.approved}",
    )
    return data


@router.get("/audit")
async def pc_audit(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
) -> Any:
    _ = current_user
    return await _proxy("GET", f"/api/audit?limit={limit}", timeout=5.0)


@router.get("/knowledge/pending")
async def pc_knowledge_pending(current_user: User = Depends(get_current_user)) -> Any:
    _ = current_user
    return await _proxy("GET", "/api/knowledge/pending", timeout=5.0)


@router.post("/knowledge/approve-all")
async def pc_knowledge_approve_all(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    data = await _proxy("POST", "/api/knowledge/approve-all", json_body={}, timeout=10.0)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource="knowledge.db",
        action="approve_all",
        status="success",
        details=f"approved={data.get('approved', 0)}",
    )
    return data


@router.post("/voice/speak")
async def pc_speak(
    payload: PCSpeakRequest,
    current_user: User = Depends(get_current_user),
) -> Any:
    _ = current_user
    return await _proxy("POST", "/api/voice/speak", json_body={"text": payload.text}, timeout=60.0)


@router.get("/gpu")
async def pc_gpu(current_user: User = Depends(get_current_user)) -> Any:
    _ = current_user
    return await _proxy("GET", "/api/gpu", timeout=6.0)


@router.post("/ollama/start")
async def pc_start_ollama(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    data = await _proxy("POST", "/api/ollama/start", json_body={}, timeout=35.0)
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource="ollama_gpu",
        action="start",
        status="success" if data.get("ollama_online") else "error",
        details=f"started={data.get('started')} already_running={data.get('already_running')}",
    )
    return data


@router.get("/update/status")
async def pc_update_status(current_user: User = Depends(get_current_user)) -> Any:
    _ = current_user
    return await _proxy("GET", "/api/update-status", timeout=5.0)


@router.post("/update/run")
async def pc_update_run(
    payload: PCUpdateRunRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    include_web = payload.include_web if payload else True
    data = await _proxy(
        "POST",
        "/api/update/run",
        json_body={"include_web": include_web},
        timeout=10.0,
    )
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource="auto_updater",
        action="run_update",
        status="success",
        details=f"include_web={include_web} started={data.get('started')}",
    )
    return data


@router.get("/update/schedule")
async def pc_update_schedule(current_user: User = Depends(get_current_user)) -> Any:
    _ = current_user
    return await _proxy("GET", "/api/update/schedule", timeout=8.0)


@router.post("/update/schedule")
async def pc_set_update_schedule(
    payload: PCAutoUpdateToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    data = await _proxy(
        "POST",
        "/api/update/schedule",
        json_body={"enabled": payload.enabled},
        timeout=12.0,
    )
    record_audit_event(
        db,
        user_id=current_user.id,
        event_type="pc_agent",
        resource="auto_updater_schedule",
        action="toggle",
        status="success",
        details=f"enabled={payload.enabled} state={data.get('state')}",
    )
    return data


@router.websocket("/ws")
async def pc_events_ws(websocket: WebSocket) -> None:
    """JWT-authenticated WebSocket proxy relaying live john-pc (:8787) telemetry & approvals."""
    token = websocket.query_params.get("token", "").strip()
    payload = decode_access_token(token) if token else None
    if not payload or not str(payload.get("sub", "")).isdigit():
        await websocket.close(code=1008, reason="Authentication required")
        return

    await websocket.accept()
    try:
        async with websockets.connect(PC_AGENT_WS_URL, open_timeout=5.0) as upstream:
            await websocket.send_text(
                json.dumps({"type": "bridge_status", "connected": True})
            )

            async def _upstream_to_client() -> None:
                async for message in upstream:
                    if isinstance(message, str):
                        await websocket.send_text(message)

            async def _client_to_upstream() -> None:
                while True:
                    msg = await websocket.receive_text()
                    if msg.strip().lower() == "ping":
                        await websocket.send_text(json.dumps({"type": "pong"}))
                    else:
                        await upstream.send(msg)

            done, pending = await asyncio.wait(
                [
                    asyncio.create_task(_upstream_to_client()),
                    asyncio.create_task(_client_to_upstream()),
                ],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            for task in done:
                exc = task.exception()
                if exc and not isinstance(exc, WebSocketDisconnect):
                    raise exc
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await websocket.send_text(
                json.dumps(
                    {
                        "type": "bridge_status",
                        "connected": False,
                        "detail": "JOHN PC bridge (127.0.0.1:8787) is offline.",
                    }
                )
            )
            await websocket.close(code=1011, reason="Upstream PC bridge unavailable")
        except Exception:
            pass
