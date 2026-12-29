"""Phase 5 unified offline/online hybrid router for JOHN PC Assistant (Dell G15 5530 Edition).

Routes between local Ollama (qwen3.5:4b, private/offline/fallback) and cloud OpenAI-compatible
providers (Gemini API or OpenRouter, stream=False). Enforces a privacy gate, sticky local tools,
capped multi-step tool loop (MAX_STEPS = 6), human approval gates, and audit.db logging.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import time
from pathlib import Path
from typing import Any, Callable

try:
    from dotenv import load_dotenv

    _HERE = Path(__file__).resolve().parent
    load_dotenv(_HERE / ".env")
    load_dotenv(_HERE.parent / ".env", override=False)
except ImportError:
    pass

import john_core
from audit_log import get_recent_events, log_event

BASE_DIR = Path(__file__).resolve().parent
LOCAL_MODEL = os.getenv("LOCAL_MODEL", "qwen3.5:4b")
CLOUD_PROVIDER = os.getenv("CLOUD_PROVIDER", "gemini").strip().lower()
CURRENT_MODE = os.getenv("JOHN_MODE", "auto").strip().lower()
if CURRENT_MODE not in {"auto", "offline", "online"}:
    CURRENT_MODE = "auto"

MAX_STEPS = 6
NET_CACHE_SECONDS = 15.0
_net_cache: dict[str, Any] = {"ts": 0.0, "online": False}

SENSITIVE_PATTERN = re.compile(
    r"(?i)\b("
    r"password|passwd|api[\s_-]?key|secret|token|otp|aadhaar|pan|bank|credential|"
    r"cpu|ram|memory|disk|battery|process|processes|pid|task manager|kill|terminate|"
    r"running apps|my pc|system status|local file|folder"
    r")\b|c:\\"
)

LOCAL_DATA_TOOLS: frozenset[str] = frozenset(
    {"get_system_status", "list_top_tasks", "close_process_by_pid"}
)

TOOL_MAP: dict[str, str] = {
    "get_system_status": "get_system_status",
    "list_top_tasks": "list_top_tasks",
    "open_app": "open_app",
    "close_process_by_pid": "close_process_by_pid",
    "check_update_status": "check_update_status",
    "update_ai_models": "update_ai_models",
    "search_learned_knowledge": "search_learned_knowledge",
}

OPENAI_TOOLS: list[dict[str, Any]] = john_core.TOOLS

SYSTEM_PROMPT = john_core.SYSTEM_PROMPT


def _cloud_config(provider: str | None = None) -> dict[str, str]:
    target = (provider or CLOUD_PROVIDER).strip().lower()
    if target == "openrouter":
        return {
            "provider": "openrouter",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key": os.getenv("OPENROUTER_API_KEY", "").strip(),
            "model": os.getenv("OPENROUTER_MODEL", "openrouter/free").strip(),
        }
    return {
        "provider": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
    }


def _build_clients() -> tuple[Any, Any, dict[str, str]]:
    from openai import OpenAI  # type: ignore[import-not-found]

    local_client = OpenAI(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        timeout=60.0,
        max_retries=1,
    )
    cfg = _cloud_config()
    cloud_client = None
    if cfg["api_key"]:
        cloud_client = OpenAI(
            base_url=cfg["base_url"],
            api_key=cfg["api_key"],
            timeout=20.0,
            max_retries=1,
        )
    return local_client, cloud_client, cfg


def invalidate_net_cache() -> None:
    """Force the next connectivity probe to run immediately."""
    _net_cache["ts"] = 0.0


def is_online(*, force_refresh: bool = False) -> bool:
    """TCP check to 1.1.1.1:443 (timeout=1.5s) cached for NET_CACHE_SECONDS."""
    now = time.monotonic()
    if not force_refresh and (now - float(_net_cache["ts"])) < NET_CACHE_SECONDS:
        return bool(_net_cache["online"])
    online = False
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=1.5):
            online = True
    except OSError:
        online = False
    _net_cache["ts"] = now
    _net_cache["online"] = online
    return online


def is_sensitive_prompt(text: str) -> bool:
    """Return True if prompt references private data or live local PC telemetry."""
    return bool(SENSITIVE_PATTERN.search(text or ""))


def serialize_assistant_message(msg: Any) -> dict[str, Any]:
    """Convert an OpenAI SDK assistant message to a plain dict with guaranteed tool_call_id values.

    Keeps mid-loop cloud-to-local handoffs schema-valid across Ollama and Gemini endpoints.
    """
    content = getattr(msg, "content", None)
    if content is None and isinstance(msg, dict):
        content = msg.get("content")

    raw_tool_calls = getattr(msg, "tool_calls", None)
    if raw_tool_calls is None and isinstance(msg, dict):
        raw_tool_calls = msg.get("tool_calls")

    out: dict[str, Any] = {
        "role": "assistant",
        "content": "" if content is None else str(content),
    }
    if raw_tool_calls:
        serialized_calls: list[dict[str, Any]] = []
        for idx, tc in enumerate(raw_tool_calls, start=1):
            tc_id = getattr(tc, "id", None) if not isinstance(tc, dict) else tc.get("id")
            fn = getattr(tc, "function", None) if not isinstance(tc, dict) else tc.get("function")
            fn_name = getattr(fn, "name", None) if not isinstance(fn, dict) else fn.get("name")
            fn_args = getattr(fn, "arguments", None) if not isinstance(fn, dict) else fn.get("arguments")
            if isinstance(fn_args, dict):
                fn_args_str = json.dumps(fn_args, ensure_ascii=False)
            else:
                fn_args_str = str(fn_args or "{}")
            safe_id = str(tc_id).strip() if tc_id else f"call_{idx}"
            if not safe_id:
                safe_id = f"call_{idx}"
            serialized_calls.append(
                {
                    "id": safe_id,
                    "type": "function",
                    "function": {
                        "name": str(fn_name or ""),
                        "arguments": fn_args_str,
                    },
                }
            )
        out["tool_calls"] = serialized_calls
    return out


def choose_backend(
    user_text: str,
    *,
    mode: str,
    sticky_local: bool,
    cloud_configured: bool,
    online: bool,
) -> str:
    """Select 'local' or 'cloud' enforcing privacy gate, sticky tools, and offline mode."""
    if mode == "offline":
        return "local"
    if sticky_local:
        return "local"
    if not cloud_configured or not online:
        return "local"
    if mode == "auto" and is_sensitive_prompt(user_text):
        return "local"
    return "cloud"


def _call_chat_completion(
    client: Any,
    *,
    model: str,
    messages: list[dict[str, Any]],
    is_cloud: bool,
    cloud_provider: str,
) -> Any:
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "tools": OPENAI_TOOLS,
        "stream": False,  # Required: avoids Gemini OpenAI-compat beta streaming tool-call bug
    }
    if is_cloud and cloud_provider == "gemini" and model == "gemini-helium":
        kwargs["reasoning_effort"] = "low"
    return client.chat.completions.create(**kwargs)


def run_hybrid_agent(
    user_message: str,
    history: list[dict[str, Any]],
    *,
    mode: str | None = None,
    local_client: Any = None,
    cloud_client: Any = None,
    cloud_cfg: dict[str, str] | None = None,
    online_override: bool | None = None,
    approval_handler: Callable[[str], bool] | None = None,
    db_path: Path | None = None,
) -> tuple[str, str]:
    """Run a single capped (MAX_STEPS = 6) hybrid turn.

    Returns (reply_text, final_backend_used) where backend is 'local' or 'cloud'.
    """
    active_mode = (mode or CURRENT_MODE).strip().lower()
    if active_mode not in {"auto", "offline", "online"}:
        active_mode = "auto"

    if local_client is None or (cloud_client is None and cloud_cfg is None):
        local_client, auto_cloud, auto_cfg = _build_clients()
        if cloud_client is None:
            cloud_client = auto_cloud
        if cloud_cfg is None:
            cloud_cfg = auto_cfg
    assert cloud_cfg is not None

    history.append({"role": "user", "content": user_message})
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}, *history[-20:]]

    sticky_local = False
    last_backend = "local"

    for step in range(1, MAX_STEPS + 1):
        net_ok = is_online() if online_override is None else online_override
        backend = choose_backend(
            user_message,
            mode=active_mode,
            sticky_local=sticky_local,
            cloud_configured=cloud_client is not None,
            online=net_ok,
        )

        msg = None
        if backend == "cloud" and cloud_client is not None:
            try:
                resp = _call_chat_completion(
                    cloud_client,
                    model=cloud_cfg["model"],
                    messages=messages,
                    is_cloud=True,
                    cloud_provider=cloud_cfg["provider"],
                )
                msg = resp.choices[0].message
                last_backend = "cloud"
            except Exception as exc:
                # Invalidate connectivity cache and fall back seamlessly to local Ollama
                invalidate_net_cache()
                log_event(
                    tool_name="cloud_fallback",
                    arguments={"provider": cloud_cfg["provider"], "model": cloud_cfg["model"]},
                    outcome_status="error",
                    result_preview=str(exc)[:300],
                    mode=active_mode,
                    backend="cloud",
                    db_path=db_path,
                )
                backend = "local"
                sticky_local = True

        if msg is None:
            try:
                resp = _call_chat_completion(
                    local_client,
                    model=LOCAL_MODEL,
                    messages=messages,
                    is_cloud=False,
                    cloud_provider=cloud_cfg["provider"],
                )
                msg = resp.choices[0].message
                last_backend = "local"
            except Exception as exc:
                err_text = f"Local Ollama ({LOCAL_MODEL}) unreachable: {exc}"
                history.append({"role": "assistant", "content": err_text})
                return err_text, "local"

        serialized = serialize_assistant_message(msg)
        tool_calls = serialized.get("tool_calls") or []
        if not tool_calls:
            final_text = serialized["content"].strip()
            history.append({"role": "assistant", "content": final_text})
            return final_text, last_backend

        messages.append(serialized)
        for tc in tool_calls:
            tc_id = tc["id"]
            fn = tc["function"]
            t_name = str(fn.get("name", ""))
            raw_args = fn.get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args or "{}")
                if not isinstance(parsed_args, dict):
                    raise json.JSONDecodeError("Arguments must be a JSON object.", str(raw_args), 0)
            except json.JSONDecodeError as exc:
                tool_out = f"Error: malformed JSON arguments for tool '{t_name}': {exc}"
                log_event(
                    tool_name=t_name,
                    arguments=str(raw_args)[:500],
                    outcome_status="error",
                    result_preview=tool_out,
                    mode=active_mode,
                    backend=last_backend,
                    db_path=db_path,
                )
                messages.append({"role": "tool", "tool_call_id": tc_id, "content": tool_out})
                continue

            if t_name in TOOL_MAP:
                if active_mode == "auto" and t_name in LOCAL_DATA_TOOLS:
                    sticky_local = True
                tool_out = john_core.execute_tool(
                    TOOL_MAP[t_name],
                    parsed_args,
                    mode=active_mode,
                    backend=last_backend,
                    approval_handler=approval_handler,
                    db_path=db_path,
                )
            else:
                tool_out = f"Blocked: tool '{t_name}' is not in TOOL_MAP."
                log_event(
                    tool_name=t_name,
                    arguments=parsed_args,
                    outcome_status="blocked",
                    result_preview=tool_out,
                    mode=active_mode,
                    backend=last_backend,
                    db_path=db_path,
                )

            messages.append({"role": "tool", "tool_call_id": tc_id, "content": tool_out})

        if step == MAX_STEPS:
            stop_msg = f"Reached step cap ({MAX_STEPS}). Stopping safely."
            history.append({"role": "assistant", "content": stop_msg})
            return stop_msg, last_backend

    return "No response produced.", last_backend


def _status_summary(mode: str) -> dict[str, Any]:
    cfg = _cloud_config()
    return {
        "mode": mode,
        "local_model": LOCAL_MODEL,
        "cloud_provider": cfg["provider"],
        "cloud_model": cfg["model"],
        "cloud_key_configured": bool(cfg["api_key"]),
        "internet_online": is_online(force_refresh=True),
    }


def _interactive_cli() -> int:
    mode = CURRENT_MODE
    history: list[dict[str, Any]] = []
    print(f"JOHN Phase 5 Hybrid Core | mode={mode} | local={LOCAL_MODEL} | cloud={CLOUD_PROVIDER}")
    print("Commands: mode auto | mode offline | mode online | status | audit | exit")

    while True:
        try:
            user_text = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting JOHN.")
            return 0
        if not user_text:
            continue
        low = user_text.lower()
        if low in {"exit", "quit"}:
            return 0
        if low in {"mode auto", "mode offline", "mode online"}:
            mode = low.split()[1]
            print(f"Switched mode to: {mode}")
            continue
        if low == "status":
            print(json.dumps(_status_summary(mode), indent=2))
            continue
        if low == "audit":
            print(json.dumps(get_recent_events(limit=10), indent=2, ensure_ascii=False))
            continue

        reply, used_backend = run_hybrid_agent(user_text, history, mode=mode)
        tag = "CLOUD" if used_backend == "cloud" else "LOCAL"
        print(f"\nJOHN [{tag}]> {reply}")


def main() -> int:
    parser = argparse.ArgumentParser(description="JOHN Phase 5 hybrid offline/online PC assistant.")
    parser.add_argument("--status", action="store_true", help="Print router status JSON and exit.")
    parser.add_argument("--mode", choices=["auto", "offline", "online"], default="", help="Override initial mode.")
    args = parser.parse_args()
    if args.mode:
        global CURRENT_MODE
        CURRENT_MODE = args.mode
    if args.status:
        print(json.dumps(_status_summary(CURRENT_MODE), indent=2))
        return 0
    return _interactive_cli()


if __name__ == "__main__":
    raise SystemExit(main())
