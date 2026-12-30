"""Unit tests for instant zero-LLM voice command parsing & safety blocks."""

from __future__ import annotations

import voice_io


def test_parse_single_and_typo_app_launches():
    assert voice_io.parse_fast_commands("open chrome") == [
        {"kind": "open_app", "target": "chrome"}
    ]
    assert voice_io.parse_fast_commands("open by fox") == [
        {"kind": "open_app", "target": "firefox"}
    ]
    assert voice_io.parse_fast_commands("open fire fox") == [
        {"kind": "open_app", "target": "firefox"}
    ]
    assert voice_io.parse_fast_commands("open project john ai") == [
        {"kind": "open_app", "target": "john ai"}
    ]
    assert voice_io.parse_fast_commands("chrome open cheyi") == [
        {"kind": "open_app", "target": "chrome"}
    ]


def test_parse_chained_commands_with_mic_on():
    steps = voice_io.parse_fast_commands("open Antigravity, open project JOHN AI, turn the mic on")
    assert steps == [
        {"kind": "open_app", "target": "antigravity"},
        {"kind": "open_app", "target": "john ai"},
        {"kind": "mic_on", "target": "listen"},
    ]


def test_parse_chained_telugu_connector():
    steps = voice_io.parse_fast_commands("open chrome tarvata open firefox")
    assert steps == [
        {"kind": "open_app", "target": "chrome"},
        {"kind": "open_app", "target": "firefox"},
    ]


def test_unsafe_and_conversational_phrases_never_fast_path():
    assert voice_io.parse_fast_commands("delete chrome and format disk") == []
    assert voice_io.parse_fast_commands("run powershell to open notepad") == []
    assert voice_io.parse_fast_commands("what is the weather in Hyderabad today") == []


def test_execute_fast_commands_logs_and_chains(monkeypatch):
    import john_core
    import audit_log

    launched = []
    logged = []
    monkeypatch.setattr(john_core, "open_app", lambda app: (launched.append(app) or ("ok", f"Launched approved app: {app}.")))
    monkeypatch.setattr(audit_log, "log_event", lambda **kw: logged.append(kw) or 1)

    summary, keep = voice_io.execute_fast_commands(
        voice_io.parse_fast_commands("open chrome, open firefox, mic on")
    )
    assert launched == ["chrome", "firefox"]
    assert keep is True
    assert "Opened chrome." in summary and "Opened firefox." in summary
    assert len(logged) == 3
    assert all("tool_name" in row and "outcome_status" in row for row in logged)
