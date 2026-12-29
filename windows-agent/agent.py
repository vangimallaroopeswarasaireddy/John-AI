"""JOHN AI Local Windows Automation Agent (Permission-Gated).

Never executes arbitrary shell commands. Only exposes read-only system telemetry,
explicitly allow-listed application launches, approved-directory filename search,
and sanitized note creation protected by a shared bearer token.
"""

from __future__ import annotations

import hmac
import os
import platform
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(title="JOHN AI Windows Agent", version="0.2.0")
_START = time.monotonic()

_APPROVED_APPS: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "explorer": "explorer.exe",
    "vscode": "code",
    "terminal": "wt.exe",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
}

_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
_SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9_-]+")


class OpenAppRequest(BaseModel):
    app: str = Field(min_length=1, max_length=40)


class FileSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=30, ge=1, le=50)


class NoteCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    content: str = Field(default="", max_length=20000)


def _approved_dirs() -> list[Path]:
    raw = os.environ.get("JOHN_APPROVED_DIRS", "").strip()
    roots: list[Path] = []
    for item in raw.split(","):
        cleaned = item.strip()
        if not cleaned:
            continue
        candidate = Path(cleaned).resolve()
        if candidate.exists() and candidate.is_dir():
            roots.append(candidate)
    return roots


def _notes_dir() -> Path:
    raw = os.environ.get("JOHN_NOTES_DIR", "").strip()
    if raw:
        return Path(raw).resolve()
    return (Path(__file__).resolve().parent.parent / "data" / "notes").resolve()


def _resolve_executable(exe_name: str) -> str | None:
    found = shutil.which(exe_name)
    if found:
        return found
    if platform.system() == "Windows":
        system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        for sub in (system_root / "System32", system_root):
            candidate = sub / exe_name
            if candidate.exists():
                return str(candidate)
    return None


def _sanitize_note_filename(title: str) -> str:
    slug = _SAFE_SLUG_RE.sub("-", title.strip()).strip("-_").lower()[:60]
    if not slug:
        slug = "note"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return f"{stamp}_{slug}.md"


def verify_agent_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.environ.get("WINDOWS_AGENT_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WINDOWS_AGENT_TOKEN is not configured on the agent.",
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing agent bearer token.",
        )
    provided = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid agent bearer token.",
        )


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "online",
        "agent": "windows-agent",
        "version": "0.2.0",
        "platform": f"{platform.system()} {platform.release()}",
        "uptime_seconds": round(time.monotonic() - _START, 1),
    }


@app.get("/telemetry", dependencies=[Depends(verify_agent_token)])
def telemetry() -> dict[str, Any]:
    data: dict[str, Any] = {
        "platform": f"{platform.system()} {platform.release()}",
        "hostname": platform.node(),
        "cpu_count": os.cpu_count() or 1,
        "uptime_seconds": round(time.monotonic() - _START, 1),
    }
    try:
        import psutil  # type: ignore[import-untyped]

        vm = psutil.virtual_memory()
        data["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        data["ram_percent"] = vm.percent
        data["ram_available_gb"] = round(vm.available / (1024**3), 2)
    except Exception:
        data["note"] = "Install psutil for CPU/RAM percentages."
    return data


@app.get("/apps", dependencies=[Depends(verify_agent_token)])
def list_approved_apps() -> dict[str, list[str]]:
    return {"approved_apps": sorted(_APPROVED_APPS.keys())}


@app.post("/apps/open", dependencies=[Depends(verify_agent_token)])
def open_approved_app(payload: OpenAppRequest) -> dict[str, Any]:
    app_key = payload.app.lower().strip()
    if app_key not in _APPROVED_APPS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Application '{app_key}' is not allow-listed.",
        )
    exe_name = _APPROVED_APPS[app_key]
    resolved = _resolve_executable(exe_name)
    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approved executable '{exe_name}' was not found on this machine.",
        )
    try:
        proc = subprocess.Popen([resolved], shell=False)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to launch '{app_key}': {exc}",
        ) from exc
    return {"app": app_key, "executable": exe_name, "pid": proc.pid, "launched": True}


@app.get("/folders", dependencies=[Depends(verify_agent_token)])
def list_approved_folders() -> dict[str, Any]:
    return {
        "approved_dirs": [str(p) for p in _approved_dirs()],
        "notes_dir": str(_notes_dir()),
    }


@app.post("/files/search", dependencies=[Depends(verify_agent_token)])
def search_approved_files(payload: FileSearchRequest) -> dict[str, Any]:
    query = payload.query.strip()
    if ".." in query or "/" in query or "\\" in query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be a filename keyword without path separators or traversal.",
        )
    needle = query.lower()
    roots = _approved_dirs()
    matches: list[dict[str, Any]] = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            current = Path(dirpath).resolve()
            if not current.is_relative_to(root):
                continue
            for fname in filenames:
                if needle not in fname.lower():
                    continue
                target = (current / fname).resolve()
                if not target.is_relative_to(root):
                    continue
                try:
                    stat = target.stat()
                except OSError:
                    continue
                matches.append(
                    {
                        "name": fname,
                        "path": str(target),
                        "root": str(root),
                        "size_bytes": stat.st_size,
                    }
                )
                if len(matches) >= payload.limit:
                    return {"query": query, "count": len(matches), "matches": matches}
    return {"query": query, "count": len(matches), "matches": matches}


@app.post("/files/note", dependencies=[Depends(verify_agent_token)])
def create_safe_note(payload: NoteCreateRequest) -> dict[str, Any]:
    notes_dir = _notes_dir()
    notes_dir.mkdir(parents=True, exist_ok=True)
    filename = _sanitize_note_filename(payload.title)
    target = (notes_dir / filename).resolve()
    if not target.is_relative_to(notes_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid note path.",
        )
    body = (
        f"# {payload.title.strip()}\n\n"
        f"_Created: {datetime.now(timezone.utc).isoformat()}_\n\n"
        f"{payload.content.strip()}\n"
    )
    target.write_text(body, encoding="utf-8")
    return {"filename": filename, "path": str(target), "size_bytes": len(body.encode("utf-8"))}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8765)
