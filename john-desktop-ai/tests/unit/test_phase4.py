"""Phase 4 unit tests (all automation actions strictly mocked)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.automation import applications, keyboard, mouse  # noqa: E402
from app.main import app  # noqa: E402


def test_list_applications_contains_allowlist():
    with TestClient(app) as client:
        res = client.get("/api/v1/applications")
    assert res.status_code == 200
    ids = {a["id"] for a in res.json()["applications"]}
    assert {"notepad", "calculator", "explorer", "vscode", "edge"}.issubset(ids)


def test_open_application_blocked_in_read_only_mode():
    with TestClient(app) as client:
        res = client.post("/api/v1/applications/open", json={"app_id": "notepad"})
    assert res.status_code == 403
    assert "read_only_mode" in res.json()["detail"]


def test_launch_rejects_unapproved_app():
    with pytest.raises(PermissionError, match="allowlist"):
        applications.launch_approved_application("cmd.exe")


def test_launch_approved_app_uses_popen_without_shell(monkeypatch):
    captured = {}

    def _fake_popen(args, shell=True):
        captured["args"] = args
        captured["shell"] = shell
        return SimpleNamespace(pid=4242)

    monkeypatch.setattr(applications.subprocess, "Popen", _fake_popen)
    res = applications.launch_approved_application("notepad")
    assert res["pid"] == 4242
    assert res["status"] == "launched"
    assert captured["shell"] is False


def test_mouse_and_keyboard_safety(monkeypatch):
    calls = []
    fake_pag = SimpleNamespace(
        FAILSAFE=False,
        size=lambda: (1920, 1080),
        moveTo=lambda x, y, duration=0: calls.append(("moveTo", x, y)),
        click=lambda x, y, clicks, button: calls.append(("click", x, y, clicks, button)),
        scroll=lambda amt: calls.append(("scroll", amt)),
        write=lambda text, interval=0: calls.append(("write", text)),
        press=lambda key: calls.append(("press", key)),
        hotkey=lambda *keys: calls.append(("hotkey", keys)),
    )
    monkeypatch.setattr(mouse, "_load_pyautogui", lambda: fake_pag)
    monkeypatch.setattr(keyboard, "_load_pyautogui", lambda: fake_pag)

    assert mouse.click_mouse(100, 200)["action"] == "click_mouse"
    with pytest.raises(ValueError, match="outside screen bounds"):
        mouse.move_mouse(2500, 100)

    assert keyboard.type_text("Hello john")["length"] == 10
    with pytest.raises(ValueError, match="maximum safe length"):
        keyboard.type_text("x" * 600)

    assert keyboard.press_key("enter")["key"] == "enter"
    with pytest.raises(PermissionError, match="allowed key"):
        keyboard.press_key("win")

    assert keyboard.press_shortcut("ctrl+s")["shortcut"] == "ctrl+s"
    with pytest.raises(PermissionError, match="allowed shortcut"):
        keyboard.press_shortcut("alt+f4")
