"""Phase 9 tests for john AI Brain tool registry and Windows app allowlist."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.security.policy import policy_engine  # noqa: E402
from app.tools import registry as reg_mod  # noqa: E402


def test_tools_endpoint_and_allowlist():
    with TestClient(app) as client:
        res = client.get("/api/v1/tools")
    assert res.status_code == 200
    assert "open_app" in {t["name"] for t in res.json()["tools"]}
    assert "notepad" in res.json()["approved_windows_apps"]


def test_tool_registry_blocks_unapproved_and_uses_shell_false(monkeypatch):
    policy_engine.set_emergency_stop(False)
    captured = {}

    def _fake_popen(args, shell=True):
        captured["args"] = args
        captured["shell"] = shell
        return SimpleNamespace(pid=1010)

    monkeypatch.setattr(reg_mod.subprocess, "Popen", _fake_popen)
    res = reg_mod.tool_registry.execute("open_app", {"app": "notepad"})
    assert res["pid"] == 1010
    assert captured["shell"] is False

    with pytest.raises(PermissionError):
        reg_mod.tool_registry.execute("open_app", {"app": "cmd.exe"})
    with pytest.raises(PermissionError):
        reg_mod.tool_registry.execute("shell", {"cmd": "dir"})

    policy_engine.set_emergency_stop(True)
    with pytest.raises(PermissionError):
        reg_mod.tool_registry.execute("wait", {"seconds": 0})
    policy_engine.set_emergency_stop(False)
