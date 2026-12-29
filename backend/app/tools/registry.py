"""Permission-controlled Tool Registry for JOHN AI.

NEVER registers arbitrary shell execution. All tools declare an explicit risk level.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import time
import webbrowser
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable

import httpx

from app.config import get_settings


class RiskLevel(str, Enum):
    READ_ONLY = "read_only"
    SAFE_ACTION = "safe_action"
    REQUIRES_CONFIRMATION = "requires_confirmation"
    RESTRICTED = "restricted"


@dataclass
class ToolDefinition:
    name: str
    description: str
    risk_level: RiskLevel
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    enabled: bool = True

    @property
    def requires_confirmation(self) -> bool:
        return self.risk_level == RiskLevel.REQUIRES_CONFIRMATION


_START_TIME = time.monotonic()

_APPROVED_WEBSITES: dict[str, str] = {
    "github": "https://github.com",
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "docs": "https://docs.python.org/3/",
}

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
_REPO_ROOT = Path(__file__).resolve().parents[3]


def _get_notes_dir() -> Path:
    settings = get_settings()
    raw = settings.john_notes_dir.strip()
    if raw:
        return Path(raw).resolve()
    return (_REPO_ROOT / "data" / "notes").resolve()


def _get_approved_dirs() -> list[Path]:
    settings = get_settings()
    raw = settings.john_approved_dirs.strip()
    roots: list[Path] = []
    if raw:
        for item in raw.split(","):
            cleaned = item.strip()
            if not cleaned:
                continue
            candidate = Path(cleaned).resolve()
            if candidate.exists() and candidate.is_dir():
                roots.append(candidate)
    notes_dir = _get_notes_dir()
    notes_dir.mkdir(parents=True, exist_ok=True)
    if notes_dir not in roots:
        roots.append(notes_dir)
    return roots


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


def windows_agent_status() -> dict[str, Any]:
    """Probe the optional local Windows Agent with a short non-blocking timeout."""
    settings = get_settings()
    url = settings.windows_agent_url.rstrip("/")
    token_set = bool(settings.windows_agent_token.strip())
    try:
        with httpx.Client(timeout=0.5, trust_env=False) as client:
            resp = client.get(f"{url}/health")
        if resp.status_code == 200:
            data = resp.json()
            return {
                "status": "online",
                "url": url,
                "token_configured": token_set,
                "version": data.get("version", "unknown"),
            }
    except Exception:
        pass
    return {
        "status": "standalone",
        "url": url,
        "token_configured": token_set,
    }


def _tool_system_status(_params: dict[str, Any]) -> dict[str, Any]:
    mem_info: dict[str, Any] = {}
    try:
        import psutil  # type: ignore[import-untyped]

        vm = psutil.virtual_memory()
        mem_info = {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "ram_percent": vm.percent,
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "ram_available_gb": round(vm.available / (1024**3), 2),
        }
        battery = psutil.sensors_battery()
        if battery is not None:
            mem_info["battery_percent"] = round(battery.percent, 1)
            mem_info["power_plugged"] = bool(battery.power_plugged)
    except Exception:
        mem_info = {"note": "Install psutil for detailed CPU/RAM/battery metrics."}

    gpu_info: dict[str, Any] = {"available": False}
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,memory.free,temperature.gpu,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
            creationflags=creationflags,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 7:
                used_mb = int(float(parts[2]))
                total_mb = int(float(parts[3]))
                gpu_info = {
                    "available": True,
                    "name": parts[0],
                    "utilization_gpu_percent": round(float(parts[1]), 1),
                    "memory_used_mb": used_mb,
                    "memory_total_mb": total_mb,
                    "memory_free_mb": int(float(parts[4])),
                    "memory_percent": round((used_mb / total_mb) * 100.0, 1) if total_mb > 0 else 0.0,
                    "temperature_c": round(float(parts[5]), 1),
                    "driver_version": parts[6],
                }
    except Exception:
        gpu_info = {"available": False}

    return {
        "platform": f"{platform.system()} {platform.release()}",
        "hostname": platform.node(),
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count() or 1,
        "uptime_seconds": round(time.monotonic() - _START_TIME, 1),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "gpu": gpu_info,
        **mem_info,
    }


def _tool_open_approved_website(params: dict[str, Any]) -> dict[str, Any]:
    site_key = str(params.get("site", "")).lower().strip()
    if site_key not in _APPROVED_WEBSITES:
        raise ValueError(
            f"Website '{site_key}' is not in the approved list: {sorted(_APPROVED_WEBSITES.keys())}"
        )
    url = _APPROVED_WEBSITES[site_key]
    opened = webbrowser.open(url)
    return {"site": site_key, "url": url, "opened": bool(opened)}


def _tool_list_approved_sites(_params: dict[str, Any]) -> dict[str, Any]:
    return {"approved_sites": _APPROVED_WEBSITES}


def _tool_list_approved_apps(_params: dict[str, Any]) -> dict[str, Any]:
    return {"approved_apps": sorted(_APPROVED_APPS.keys())}


def _tool_open_approved_app(params: dict[str, Any]) -> dict[str, Any]:
    app_key = str(params.get("app", "")).lower().strip()
    if app_key not in _APPROVED_APPS:
        raise ValueError(
            f"Application '{app_key}' is not in the approved list: {sorted(_APPROVED_APPS.keys())}"
        )

    settings = get_settings()
    token = settings.windows_agent_token.strip()
    if token:
        url = settings.windows_agent_url.rstrip("/")
        try:
            with httpx.Client(timeout=2.0, trust_env=False) as client:
                resp = client.post(
                    f"{url}/apps/open",
                    json={"app": app_key},
                    headers={"Authorization": f"Bearer {token}"},
                )
            if resp.status_code == 200:
                return {"mode": "windows_agent", **resp.json()}
            detail = resp.text[:200]
            try:
                detail = str(resp.json().get("detail", detail))
            except Exception:
                pass
            raise ValueError(f"Windows Agent rejected launch ({resp.status_code}): {detail}")
        except httpx.HTTPError:
            pass

    exe_name = _APPROVED_APPS[app_key]
    resolved = _resolve_executable(exe_name)
    if not resolved:
        raise ValueError(f"Approved executable '{exe_name}' was not found on this machine.")
    proc = subprocess.Popen([resolved], shell=False)
    return {
        "mode": "direct_allowlist",
        "app": app_key,
        "executable": exe_name,
        "pid": proc.pid,
        "launched": True,
    }


def _tool_search_approved_files(params: dict[str, Any]) -> dict[str, Any]:
    query = str(params.get("query", "")).strip()
    if not query:
        raise ValueError("Search query is required.")
    if ".." in query or "/" in query or "\\" in query or len(query) > 120:
        raise ValueError(
            "Query must be a filename keyword without path separators or traversal."
        )
    limit = max(1, min(50, int(params.get("limit", 30))))
    needle = query.lower()
    roots = _get_approved_dirs()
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
                if len(matches) >= limit:
                    return {
                        "query": query,
                        "searched_roots": [str(r) for r in roots],
                        "count": len(matches),
                        "matches": matches,
                    }
    return {
        "query": query,
        "searched_roots": [str(r) for r in roots],
        "count": len(matches),
        "matches": matches,
    }


def _tool_create_note(params: dict[str, Any]) -> dict[str, Any]:
    title = str(params.get("title", "")).strip()
    content = str(params.get("content", ""))
    if not title:
        raise ValueError("Note title is required.")
    if len(title) > 80:
        raise ValueError("Note title must be 80 characters or fewer.")
    if len(content) > 20000:
        raise ValueError("Note content exceeds 20,000 character limit.")
    if ".." in title or "/" in title or "\\" in title:
        raise ValueError("Note title must not contain path separators or traversal.")

    notes_dir = _get_notes_dir()
    notes_dir.mkdir(parents=True, exist_ok=True)
    slug = _SAFE_SLUG_RE.sub("-", title).strip("-_").lower()[:60] or "note"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"{stamp}_{slug}.md"
    target = (notes_dir / filename).resolve()
    if not target.is_relative_to(notes_dir):
        raise ValueError("Resolved note path escapes the approved notes directory.")

    body = (
        f"# {title}\n\n"
        f"_Created: {datetime.now(timezone.utc).isoformat()}_\n\n"
        f"{content.strip()}\n"
    )
    target.write_text(body, encoding="utf-8")
    return {
        "filename": filename,
        "path": str(target),
        "size_bytes": len(body.encode("utf-8")),
    }


def _tool_list_notes(_params: dict[str, Any]) -> dict[str, Any]:
    notes_dir = _get_notes_dir()
    notes_dir.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for entry in sorted(notes_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        resolved = entry.resolve()
        if not resolved.is_file() or not resolved.is_relative_to(notes_dir):
            continue
        if resolved.suffix.lower() not in {".md", ".txt"}:
            continue
        stat = resolved.stat()
        items.append(
            {
                "filename": resolved.name,
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            }
        )
        if len(items) >= 50:
            break
    return {"notes_dir": str(notes_dir), "count": len(items), "notes": items}


def _tool_delete_file_placeholder(_params: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "policy_disabled",
        "message": "File deletion remains disabled by policy pending explicit interactive confirmation workflow.",
    }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self.emergency_stop_active: bool = False
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register(
            ToolDefinition(
                name="system.status",
                description="Read safe host diagnostics (OS, CPU count, uptime, optional RAM/battery).",
                risk_level=RiskLevel.READ_ONLY,
                handler=_tool_system_status,
            )
        )
        self.register(
            ToolDefinition(
                name="browser.approved_sites",
                description="List websites permitted for quick launch.",
                risk_level=RiskLevel.READ_ONLY,
                handler=_tool_list_approved_sites,
            )
        )
        self.register(
            ToolDefinition(
                name="browser.open_approved",
                description="Open an allow-listed website in the default browser.",
                risk_level=RiskLevel.SAFE_ACTION,
                handler=_tool_open_approved_website,
            )
        )
        self.register(
            ToolDefinition(
                name="apps.approved_list",
                description="List desktop applications permitted for safe launch.",
                risk_level=RiskLevel.READ_ONLY,
                handler=_tool_list_approved_apps,
            )
        )
        self.register(
            ToolDefinition(
                name="apps.open_approved",
                description="Launch an allow-listed desktop app via Windows Agent or local allowlist (never shell=True).",
                risk_level=RiskLevel.SAFE_ACTION,
                handler=_tool_open_approved_app,
            )
        )
        self.register(
            ToolDefinition(
                name="files.search_approved",
                description="Search filenames inside approved directories only (strict path containment).",
                risk_level=RiskLevel.READ_ONLY,
                handler=_tool_search_approved_files,
            )
        )
        self.register(
            ToolDefinition(
                name="notes.create",
                description="Create a sanitized Markdown note inside the approved JOHN notes directory.",
                risk_level=RiskLevel.SAFE_ACTION,
                handler=_tool_create_note,
            )
        )
        self.register(
            ToolDefinition(
                name="notes.list",
                description="List saved Markdown/text notes inside the approved JOHN notes directory.",
                risk_level=RiskLevel.READ_ONLY,
                handler=_tool_list_notes,
            )
        )
        self.register(
            ToolDefinition(
                name="files.delete",
                description="Delete a file (explicit confirmation required; disabled by policy).",
                risk_level=RiskLevel.REQUIRES_CONFIRMATION,
                handler=_tool_delete_file_placeholder,
                enabled=False,
            )
        )

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "risk_level": t.risk_level.value,
                "requires_confirmation": t.requires_confirmation,
                "enabled": t.enabled,
            }
            for t in self._tools.values()
        ]

    def execute(
        self,
        name: str,
        params: dict[str, Any] | None = None,
        *,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        if self.emergency_stop_active:
            raise PermissionError(
                "Global automation emergency stop is active. Reset emergency stop before running tools."
            )
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"Tool '{name}' is not registered.")
        if not tool.enabled:
            raise PermissionError(f"Tool '{name}' is currently disabled by policy.")
        if tool.risk_level == RiskLevel.RESTRICTED:
            raise PermissionError(f"Tool '{name}' is restricted and cannot be executed.")
        if tool.requires_confirmation and not confirmed:
            raise PermissionError(
                f"Tool '{name}' requires explicit user confirmation (confirmed=true)."
            )
        return tool.handler(params or {})

    def set_emergency_stop(self, active: bool) -> bool:
        self.emergency_stop_active = bool(active)
        return self.emergency_stop_active


tool_registry = ToolRegistry()
