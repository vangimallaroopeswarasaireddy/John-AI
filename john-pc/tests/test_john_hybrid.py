"""Unit tests for john_core.py and john_hybrid.py (mocked LLM & GUI calls)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import audit_log  # noqa: E402
import john_core  # noqa: E402
import john_hybrid  # noqa: E402


class _FakeResp:
    def __init__(self, message):
        self.choices = [SimpleNamespace(message=message)]


class _FakeClient:
    def __init__(self, fn):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=fn))


def test_allowlist_and_approval_gate(tmp_path: Path):
    db = tmp_path / "audit.db"
    blocked = john_core.execute_tool("open_app", {"app_name": "powershell"}, db_path=db)
    assert "Blocked" in blocked

    unknown = john_core.execute_tool("arbitrary_shell", {"cmd": "whoami"}, db_path=db)
    assert "Blocked" in unknown

    cancelled = john_core.execute_tool(
        "close_process_by_pid",
        {"pid": os.getpid()},
        approval_handler=lambda _: False,
        db_path=db,
    )
    assert "Cancelled" in cancelled

    sys_blk = john_core.execute_tool("close_process_by_pid", {"pid": 4}, db_path=db)
    assert "Blocked" in sys_blk

    outcomes = [r["outcome_status"] for r in audit_log.get_recent_events(limit=10, db_path=db)]
    assert "cancelled" in outcomes
    assert outcomes.count("blocked") == 3


def test_privacy_gate_and_sticky_local_tools(tmp_path: Path):
    db = tmp_path / "audit.db"
    assert (
        john_hybrid.choose_backend(
            "Check my CPU and RAM",
            mode="auto",
            sticky_local=False,
            cloud_configured=True,
            online=True,
        )
        == "local"
    )
    assert (
        john_hybrid.choose_backend(
            "What is my API_KEY?",
            mode="auto",
            sticky_local=False,
            cloud_configured=True,
            online=True,
        )
        == "local"
    )
    assert (
        john_hybrid.choose_backend(
            "Tell me a short fact about Saturn",
            mode="auto",
            sticky_local=False,
            cloud_configured=True,
            online=True,
        )
        == "cloud"
    )

    step = {"n": 0}

    def _local_fn(**kwargs):
        assert kwargs["stream"] is False
        step["n"] += 1
        if step["n"] == 1:
            return _FakeResp(
                SimpleNamespace(
                    content="",
                    tool_calls=[
                        SimpleNamespace(
                            id="",
                            function=SimpleNamespace(name="get_system_status", arguments="{}"),
                        )
                    ],
                )
            )
        return _FakeResp(SimpleNamespace(content="Done locally.", tool_calls=None))

    def _cloud_forbidden(**_kwargs):
        raise AssertionError("Cloud must never be called after sticky local tool.")

    reply, backend = john_hybrid.run_hybrid_agent(
        "General greeting",
        [],
        mode="auto",
        local_client=_FakeClient(_local_fn),
        cloud_client=_FakeClient(_cloud_forbidden),
        cloud_cfg={"provider": "gemini", "model": "gemini-2.5-flash", "api_key": "x"},
        online_override=True,
        db_path=db,
    )
    assert backend == "local"
    assert reply == "Done locally."


def test_cloud_error_fallback_stream_false_and_step_cap(tmp_path: Path):
    db = tmp_path / "audit.db"
    seen_streams: list[object] = []

    def _cloud_err(**kwargs):
        seen_streams.append(kwargs.get("stream"))
        raise RuntimeError("Simulated APITimeoutError")

    def _local_ok(**kwargs):
        seen_streams.append(kwargs.get("stream"))
        return _FakeResp(SimpleNamespace(content="Local fallback succeeded.", tool_calls=None))

    reply, backend = john_hybrid.run_hybrid_agent(
        "Summarize async IO",
        [],
        mode="auto",
        local_client=_FakeClient(_local_ok),
        cloud_client=_FakeClient(_cloud_err),
        cloud_cfg={"provider": "gemini", "model": "gemini-2.5-flash", "api_key": "x"},
        online_override=True,
        db_path=db,
    )
    assert backend == "local"
    assert "Local fallback" in reply
    assert seen_streams and all(s is False for s in seen_streams)

    # Loop cap terminates cleanly at MAX_STEPS = 6
    def _loop_fn(**_kwargs):
        return _FakeResp(
            SimpleNamespace(
                content="",
                tool_calls=[
                    SimpleNamespace(
                        id="c1",
                        function=SimpleNamespace(name="check_update_status", arguments="{}"),
                    )
                ],
            )
        )

    cap_reply, _ = john_hybrid.run_hybrid_agent(
        "loop",
        [],
        mode="offline",
        local_client=_FakeClient(_loop_fn),
        cloud_client=None,
        cloud_cfg={"provider": "gemini", "model": "gemini-2.5-flash", "api_key": ""},
        online_override=False,
        db_path=db,
    )
    assert f"step cap ({john_hybrid.MAX_STEPS})" in cap_reply


def test_serialize_and_malformed_json_recovery(tmp_path: Path):
    db = tmp_path / "audit.db"
    msg = SimpleNamespace(
        content=None,
        tool_calls=[SimpleNamespace(id="", function=SimpleNamespace(name="open_app", arguments="{bad"))],
    )
    ser = john_hybrid.serialize_assistant_message(msg)
    assert ser["tool_calls"][0]["id"] == "call_1"

    turns = {"n": 0}

    def _local_bad_json(**_kwargs):
        turns["n"] += 1
        if turns["n"] == 1:
            return _FakeResp(msg)
        return _FakeResp(SimpleNamespace(content="Recovered cleanly.", tool_calls=None))

    reply, _ = john_hybrid.run_hybrid_agent(
        "bad json test",
        [],
        mode="offline",
        local_client=_FakeClient(_local_bad_json),
        cloud_client=None,
        cloud_cfg={"provider": "gemini", "model": "gemini-2.5-flash", "api_key": ""},
        online_override=False,
        db_path=db,
    )
    assert reply == "Recovered cleanly."
    latest = audit_log.get_recent_events(limit=1, db_path=db)[0]
    assert latest["outcome_status"] == "error"
    assert "malformed JSON" in latest["result_preview"]
