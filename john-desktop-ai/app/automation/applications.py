"""Allow-listed Windows application launcher (never accepts arbitrary paths)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class ApprovedApp:
    id: str
    display_name: str
    executable: str
    description: str


APPROVED_APPS: dict[str, ApprovedApp] = {
    "notepad": ApprovedApp("notepad", "Notepad", "notepad.exe", "Windows text editor"),
    "calculator": ApprovedApp("calculator", "Calculator", "calc.exe", "Windows calculator"),
    "explorer": ApprovedApp("explorer", "File Explorer", "explorer.exe", "Windows file browser"),
    "vscode": ApprovedApp("vscode", "Visual Studio Code", "code", "Code editor"),
    "terminal": ApprovedApp("terminal", "Windows Terminal", "wt.exe", "Windows Terminal"),
    "chrome": ApprovedApp("chrome", "Google Chrome", "chrome", "Web browser"),
    "firefox": ApprovedApp("firefox", "Mozilla Firefox", "firefox", "Web browser"),
    "edge": ApprovedApp("edge", "Microsoft Edge", "msedge", "Web browser"),
}


class ApplicationError(RuntimeError):
    """Raised when launching an application is denied or fails."""


def list_approved_applications() -> list[dict[str, str | bool]]:
    result = []
    for app in APPROVED_APPS.values():
        result.append(
            {
                "id": app.id,
                "display_name": app.display_name,
                "executable": app.executable,
                "description": app.description,
                "found_on_path": shutil.which(app.executable) is not None,
            }
        )
    return result


def launch_approved_application(app_id: str) -> dict[str, str | int]:
    key = app_id.strip().lower()
    if key not in APPROVED_APPS:
        raise PermissionError(
            f"Application '{app_id}' is not in the approved allowlist: {sorted(APPROVED_APPS.keys())}"
        )
    app = APPROVED_APPS[key]
    resolved = shutil.which(app.executable) or app.executable
    try:
        proc = subprocess.Popen([resolved], shell=False)
    except OSError as exc:
        raise ApplicationError(f"Failed to launch {app.display_name}: {exc}") from exc
    return {
        "app_id": app.id,
        "display_name": app.display_name,
        "pid": proc.pid,
        "status": "launched",
    }
