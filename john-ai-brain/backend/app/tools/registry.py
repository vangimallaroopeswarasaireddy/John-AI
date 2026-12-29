"""Strict allow-listed tool registry (never executes arbitrary shell commands)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Callable

from app.security.policy import policy_engine

APPROVED_WINDOWS_APPS: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "explorer": "explorer.exe",
    "vscode": "code",
    "terminal": "wt.exe",
    "chrome": "chrome",
    "firefox": "firefox",
    "edge": "msedge",
}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    risk_level: str  # low | medium | high
    requires_approval: bool
    handler: Callable[[dict[str, Any]], dict[str, Any]]


def _open_app(params: dict[str, Any]) -> dict[str, Any]:
    app_id = str(params.get("app", "")).strip().lower()
    if app_id not in APPROVED_WINDOWS_APPS:
        raise PermissionError(f"App '{app_id}' is not in APPROVED_WINDOWS_APPS.")
    exe = APPROVED_WINDOWS_APPS[app_id]
    resolved = shutil.which(exe) or exe
    proc = subprocess.Popen([resolved], shell=False)
    return {"app": app_id, "pid": proc.pid, "status": "launched"}


def _type_text(params: dict[str, Any]) -> dict[str, Any]:
    text = str(params.get("text", ""))
    if not text or len(text) > 500:
        raise ValueError("text must be 1..500 characters.")
    try:
        import pyautogui  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("pyautogui not installed.") from exc
    pyautogui.FAILSAFE = True
    pyautogui.write(text, interval=0.02)
    return {"typed_length": len(text)}


def _wait(params: dict[str, Any]) -> dict[str, Any]:
    import time

    secs = max(0.0, min(float(params.get("seconds", 0.5)), 5.0))
    time.sleep(secs)
    return {"waited_seconds": secs}


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {
            "open_app": ToolSpec("open_app", "Launch an allow-listed Windows app.", "low", True, _open_app),
            "type_text": ToolSpec("type_text", "Type validated text (<=500 chars).", "medium", True, _type_text),
            "wait": ToolSpec("wait", "Pause briefly (<=5s).", "low", False, _wait),
        }

    def list_specs(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "risk_level": t.risk_level,
                "requires_approval": t.requires_approval,
            }
            for t in self._tools.values()
        ]

    def execute(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        if policy_engine.emergency_stop_active:
            raise PermissionError("Execution blocked: emergency stop is active.")
        spec = self._tools.get(name.strip().lower())
        if spec is None:
            raise PermissionError(f"Tool '{name}' is not registered.")
        return spec.handler(params)


tool_registry = ToolRegistry()
