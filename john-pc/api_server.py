"""Phase 9 optional FastAPI + WebSocket Command Center bridge for JOHN PC Assistant.

Strictly bound to 127.0.0.1 (never expose publicly without authentication).
For private remote access from Android, tunnel over Tailscale.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import threading
import urllib.request
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import audit_log
import auto_updater
import john_core
import john_hybrid
import web_learner

BASE_DIR = Path(__file__).resolve().parent
UPDATE_STATUS_FILE = BASE_DIR / "update_status.json"

_state_lock = threading.Lock()
_update_lock = threading.Lock()
_update_running = False
_active_mode: Literal["auto", "offline", "online"] = (
    john_hybrid.CURRENT_MODE if john_hybrid.CURRENT_MODE in {"auto", "offline", "online"} else "auto"  # type: ignore[assignment]
)
_chat_history: list[dict[str, Any]] = []
_pending_approvals: dict[str, dict[str, Any]] = {}
_ws_clients: set[WebSocket] = set()
_event_loop: asyncio.AbstractEventLoop | None = None


def _broadcast_sync(event: dict[str, Any]) -> None:
    if _event_loop is None or not _ws_clients:
        return
    asyncio.run_coroutine_threadsafe(_broadcast(event), _event_loop)


async def _broadcast(event: dict[str, Any]) -> None:
    dead: list[WebSocket] = []
    payload = json.dumps(event, ensure_ascii=False)
    for ws in list(_ws_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


def _read_update_status() -> dict[str, Any]:
    data: dict[str, Any]
    if not UPDATE_STATUS_FILE.exists():
        data = {"status": "never_run", "notes": "No update check has run yet."}
    else:
        try:
            data = json.loads(UPDATE_STATUS_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            data = {"status": "error", "notes": f"Could not read update_status.json: {exc}"}
    data["running"] = _update_running
    return data


def _read_ollama_gpu_info() -> dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("http://127.0.0.1:11434/api/ps", timeout=1.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        loaded = []
        for m in payload.get("models", []):
            size = int(m.get("size") or 0)
            size_vram = int(m.get("size_vram") or 0)
            gpu_pct = round((size_vram / size) * 100.0, 1) if size > 0 else 0.0
            loaded.append(
                {
                    "name": m.get("name"),
                    "size_mb": round(size / (1024 * 1024), 1),
                    "vram_mb": round(size_vram / (1024 * 1024), 1),
                    "gpu_offload_percent": gpu_pct,
                }
            )
        return {"ollama_online": True, "loaded_models": loaded}
    except Exception:
        return {"ollama_online": False, "loaded_models": []}


def _run_update_worker(include_web: bool) -> None:
    global _update_running
    try:
        _broadcast_sync({"type": "update_started", "include_web": include_web})
        report = auto_updater.run_full_update(include_web=include_web)
        report["running"] = False
        _broadcast_sync({"type": "update_finished", "update_status": report})
    except Exception as exc:
        _broadcast_sync(
            {
                "type": "update_finished",
                "update_status": {"status": "error", "running": False, "notes": str(exc)},
            }
        )
    finally:
        with _update_lock:
            _update_running = False


def _hud_approval_handler(prompt_text: str, timeout_seconds: float = 120.0) -> bool:
    """Pause worker thread until user clicks Approve or Decline in the HUD (default Deny on timeout)."""
    approval_id = uuid.uuid4().hex[:12]
    evt = threading.Event()
    record: dict[str, Any] = {
        "id": approval_id,
        "prompt": prompt_text,
        "event": evt,
        "approved": False,
    }
    with _state_lock:
        _pending_approvals[approval_id] = record

    _broadcast_sync(
        {
            "type": "approval_requested",
            "approval": {"id": approval_id, "prompt": prompt_text},
        }
    )
    evt.wait(timeout=timeout_seconds)
    with _state_lock:
        resolved = _pending_approvals.pop(approval_id, record)
    _broadcast_sync({"type": "approval_resolved", "id": approval_id, "approved": bool(resolved["approved"])})
    return bool(resolved["approved"])


async def _telemetry_loop() -> None:
    while True:
        await asyncio.sleep(4.0)
        if _ws_clients:
            sys_data = await run_in_threadpool(john_core.get_system_status)
            await _broadcast({"type": "telemetry", "system": sys_data, "mode": _active_mode})


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _event_loop
    _event_loop = asyncio.get_running_loop()
    task = asyncio.create_task(_telemetry_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title="JOHN PC Command Center Bridge",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5176",
        "http://127.0.0.1:5176",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class ModeRequest(BaseModel):
    mode: Literal["auto", "offline", "online"]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ApprovalDecision(BaseModel):
    approved: bool


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class UpdateRunRequest(BaseModel):
    include_web: bool = True


class AutoUpdateToggleRequest(BaseModel):
    enabled: bool


def _read_auto_update_schedule() -> dict[str, Any]:
    """Read Windows Task Scheduler state for JohnAutoUpdater (non-blocking, safe fallback)."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = (
        "$t = Get-ScheduledTask -TaskName 'JohnAutoUpdater' -ErrorAction SilentlyContinue; "
        "if (-not $t) { ConvertTo-Json @{exists=$false; enabled=$false; state='Missing'; next_run=$null} -Compress } "
        "else { $i = Get-ScheduledTaskInfo -TaskName 'JohnAutoUpdater' -ErrorAction SilentlyContinue; "
        "ConvertTo-Json @{exists=$true; enabled=($t.State -ne 'Disabled'); state=[string]$t.State; "
        "next_run=$(if ($i.NextRunTime) { $i.NextRunTime.ToString('o') } else { $null }); "
        "last_run=$(if ($i.LastRunTime) { $i.LastRunTime.ToString('o') } else { $null }); "
        "last_result=$i.LastTaskResult} -Compress }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=6.0,
            check=False,
            creationflags=creationflags,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        return {"exists": False, "enabled": False, "state": f"error: {exc}"}
    return {"exists": False, "enabled": False, "state": "unknown"}


def _set_auto_update_enabled(enabled: bool) -> dict[str, Any]:
    """Enable or disable the existing JohnAutoUpdater scheduled task safely."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    verb = "Enable-ScheduledTask" if enabled else "Disable-ScheduledTask"
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", f"{verb} -TaskName 'JohnAutoUpdater' | Out-Null"],
        capture_output=True,
        text=True,
        timeout=8.0,
        check=False,
        creationflags=creationflags,
    )
    return _read_auto_update_schedule()


@app.get("/api/status")
async def get_status() -> dict[str, Any]:
    sys_data = await run_in_threadpool(john_core.get_system_status)
    router_info = await run_in_threadpool(john_hybrid._status_summary, _active_mode)
    pending_rag = await run_in_threadpool(web_learner.list_pending)
    with _state_lock:
        approvals = [
            {"id": k, "prompt": v["prompt"]} for k, v in _pending_approvals.items()
        ]
    return {
        "system": sys_data,
        "router": router_info,
        "update_status": _read_update_status(),
        "pending_knowledge_count": len(pending_rag),
        "pending_approvals": approvals,
    }


@app.post("/api/mode")
async def set_mode(payload: ModeRequest) -> dict[str, str]:
    global _active_mode
    _active_mode = payload.mode
    await _broadcast({"type": "mode_changed", "mode": _active_mode})
    return {"mode": _active_mode}


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, Any]:
    msg = payload.message.strip()
    reply, backend = await run_in_threadpool(
        john_hybrid.run_hybrid_agent,
        msg,
        _chat_history,
        mode=_active_mode,
        approval_handler=_hud_approval_handler,
    )
    audit_rows = audit_log.get_recent_events(limit=15)
    result = {
        "message": msg,
        "reply": reply,
        "backend": backend,
        "mode": _active_mode,
        "audit": audit_rows,
    }
    await _broadcast({"type": "chat_reply", **result})
    return result


@app.get("/api/approvals")
def list_approvals() -> list[dict[str, str]]:
    with _state_lock:
        return [{"id": k, "prompt": v["prompt"]} for k, v in _pending_approvals.items()]


@app.post("/api/approvals/{approval_id}")
def resolve_approval(approval_id: str, payload: ApprovalDecision) -> dict[str, Any]:
    with _state_lock:
        record = _pending_approvals.get(approval_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Pending approval not found.")
        record["approved"] = payload.approved
        record["event"].set()
    return {"id": approval_id, "approved": payload.approved}


@app.get("/api/audit")
def get_audit(limit: int = 25) -> list[dict[str, Any]]:
    return audit_log.get_recent_events(limit=max(1, min(limit, 100)))


@app.get("/api/knowledge/pending")
def get_pending_knowledge() -> list[dict[str, Any]]:
    return web_learner.list_pending()


@app.post("/api/knowledge/approve-all")
async def approve_all_knowledge() -> dict[str, int]:
    count = await run_in_threadpool(web_learner.approve_all_pending)
    await _broadcast({"type": "knowledge_updated", "approved": count})
    return {"approved": count}


@app.get("/api/update-status")
def get_update_status() -> dict[str, Any]:
    return _read_update_status()


@app.get("/api/update/schedule")
async def get_update_schedule() -> dict[str, Any]:
    return await run_in_threadpool(_read_auto_update_schedule)


@app.post("/api/update/schedule")
async def set_update_schedule(payload: AutoUpdateToggleRequest) -> dict[str, Any]:
    result = await run_in_threadpool(_set_auto_update_enabled, payload.enabled)
    await _broadcast({"type": "auto_update_changed", "schedule": result})
    return result


@app.post("/api/update/run")
async def run_update(payload: UpdateRunRequest | None = None) -> dict[str, Any]:
    global _update_running
    include_web = payload.include_web if payload else True
    with _update_lock:
        if _update_running:
            return {"started": False, "already_running": True, "update_status": _read_update_status()}
        _update_running = True
    thread = threading.Thread(
        target=_run_update_worker,
        args=(include_web,),
        daemon=True,
        name="john-update-worker",
    )
    thread.start()
    return {"started": True, "already_running": False, "update_status": _read_update_status()}


@app.get("/api/gpu")
async def get_gpu() -> dict[str, Any]:
    gpu = await run_in_threadpool(john_core.get_gpu_status)
    ollama = await run_in_threadpool(_read_ollama_gpu_info)
    return {"gpu": gpu, **ollama}


@app.post("/api/ollama/start")
async def start_ollama_gpu() -> dict[str, Any]:
    def _ensure() -> dict[str, Any]:
        if auto_updater._ollama_is_reachable(timeout=1.5):
            return {"started": False, "already_running": True, **_read_ollama_gpu_info()}
        proc = auto_updater._ensure_ollama_running(wait_seconds=25.0)
        info = _read_ollama_gpu_info()
        return {"started": proc is not None, "already_running": False, **info}

    result = await run_in_threadpool(_ensure)
    await _broadcast({"type": "ollama_status", **result})
    return result


@app.post("/api/voice/speak")
async def speak(payload: SpeakRequest) -> dict[str, Any]:
    def _do_speak() -> bool:
        import voice_io

        return voice_io.speak_text(payload.text)

    ok = await run_in_threadpool(_do_speak)
    return {"spoken": ok}


@app.websocket("/ws/events")
async def ws_events(websocket: WebSocket) -> None:
    await websocket.accept()
    _ws_clients.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _ws_clients.discard(websocket)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8787)
