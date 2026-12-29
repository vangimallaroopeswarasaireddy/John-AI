"""Unit tests for auto_updater.py (mocked network, Ollama, web_learner, and win11toast)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import auto_updater as au  # noqa: E402


def test_toast_payload_branches():
    # Silent when nothing updated and no errors
    assert (
        au.build_toast_payload(
            {"models": {"updated": [], "failed": []}, "web_learning": {"added": 0, "updated": 0}}
        )
        is None
    )

    # Combined models + articles, shortened list > 3
    p = au.build_toast_payload(
        {
            "models": {"updated": ["m1", "m2", "m3", "m4"], "failed": []},
            "web_learning": {"status": "ok", "added": 2, "updated": 1, "auto_approve_trusted": False},
        }
    )
    assert p is not None
    assert p[0] == "JOHN: 4 Model(s), 3 Article(s)"
    assert "(+1 more)" in p[1]
    assert "(pending review)" in p[1]
    assert p[2] == "short"

    # Partial success -> long duration
    p_part = au.build_toast_payload(
        {
            "models": {"updated": ["qwen3.5:4b"], "failed": [{"model": "x:1", "error": "E" * 120}]},
            "web_learning": {"status": "ok", "added": 0, "updated": 0},
        }
    )
    assert p_part is not None
    assert p_part[0] == "JOHN Updater: Partial Success"
    assert p_part[2] == "long"
    assert "..." in p_part[1]

    # Errors only (models + web)
    p_err = au.build_toast_payload(
        {
            "models": {"updated": [], "failed": [{"model": "x:1", "error": "boom"}]},
            "web_learning": {"status": "error", "error": "missing embed model"},
        }
    )
    assert p_err is not None
    assert p_err[0] == "JOHN Updater: Models & Web Failed"
    assert p_err[2] == "long"


def test_offline_and_low_disk_skip_cleanly(tmp_path: Path, monkeypatch):
    status_file = tmp_path / "update_status.json"
    log_file = tmp_path / "update.log"
    monkeypatch.setattr(au, "STATUS_FILE", status_file)
    monkeypatch.setattr(au, "LOG_FILE", log_file)
    monkeypatch.setattr(au, "has_internet", lambda: False)
    monkeypatch.setattr(au, "get_free_disk_gb", lambda _d="C:\\": 200.0)

    r_off = au.run_full_update(include_web=True)
    assert r_off["status"] == "skipped_offline"
    assert json.loads(status_file.read_text(encoding="utf-8"))["status"] == "skipped_offline"

    monkeypatch.setattr(au, "has_internet", lambda: True)
    monkeypatch.setattr(au, "get_free_disk_gb", lambda _d="C:\\": 5.0)
    r_low = au.run_full_update(include_web=True)
    assert r_low["status"] == "skipped_low_disk"


def test_pythonw_stdout_none_and_embed_check():
    orig = sys.stdout
    sys.stdout = None
    try:
        au._safe_print("safe under pythonw")
    finally:
        sys.stdout = orig

    assert au._has_embed_model({"nomic-embed-text:latest": "abc"}) is True
    assert au._has_embed_model({"qwen3.5:4b": "def"}) is False


def test_full_update_signature_and_mocked_ok(tmp_path: Path, monkeypatch):
    status_file = tmp_path / "update_status.json"
    log_file = tmp_path / "update.log"
    monkeypatch.setattr(au, "STATUS_FILE", status_file)
    monkeypatch.setattr(au, "LOG_FILE", log_file)
    monkeypatch.setattr(au, "has_internet", lambda: True)
    monkeypatch.setattr(au, "get_free_disk_gb", lambda _d="C:\\": 150.0)
    monkeypatch.setattr(au, "_ensure_ollama_running", lambda: None)
    monkeypatch.setattr(
        au,
        "_check_and_update_models",
        lambda: (
            {"updated": [], "up_to_date": ["qwen3.5:4b", "nomic-embed-text:latest"], "skipped": [], "failed": []},
            True,
            {"qwen3.5:4b": "d1", "nomic-embed-text:latest": "d2"},
        ),
    )
    monkeypatch.setattr(au, "audit_outdated_pip_packages", lambda: [])
    toasted: list[bool] = []
    monkeypatch.setattr(au, "notify_from_report", lambda _r: toasted.append(True) or True)

    # Backward-compatible include_web=False path
    report = au.run_full_update(include_web=False)
    assert report["status"] == "ok"
    assert report["web_learning"]["status"] == "skipped"
    assert toasted == [True]


def test_resolve_pip_python_prefers_console_exe(tmp_path: Path, monkeypatch):
    py = tmp_path / "python.exe"
    pyw = tmp_path / "pythonw.exe"
    py.write_bytes(b"")
    pyw.write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(pyw))
    assert au._resolve_pip_python() == str(py)


def test_ollama_auto_start_skipped_when_already_up(monkeypatch):
    monkeypatch.setattr(au, "_ollama_is_reachable", lambda timeout=2.0: True)
    called = []
    monkeypatch.setattr(au, "_find_ollama_exe", lambda: called.append(True) or None)
    assert au._ensure_ollama_running() is None
    assert called == []
