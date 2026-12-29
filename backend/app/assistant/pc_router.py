"""Intent router for delegating local PC & Ollama queries from Command chat to john-pc (:8787)."""

from __future__ import annotations

import re

from fastapi import HTTPException

from app.api import pc_agent

# Explicit phrases where the user unmistakably asks for the local PC Agent / Ollama.
_EXPLICIT_PC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:ask|use|via|with|query|run\s+on)\s+(?:local\s+)?ollama\b", re.I),
    re.compile(r"\b(?:local\s+ollama|ollama\s+local|qwen3\.5(?::4b)?)\b", re.I),
    re.compile(r"\b(?:pc[\s_-]?agent|john[\s_-]?pc)\b", re.I),
)

# Implicit live-PC telemetry / Dell hardware queries (only matched when NOT coding/educational).
_IMPLICIT_PC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:my|this\s+pc'?s?|laptop'?s?|dell'?s?|system'?s?|current|live|right\s+now)\b.{0,28}"
        r"\b(?:cpu|ram|memory\s+usage|gpu|vram|battery|disk|storage|temperature|processes|uptime|volume|brightness)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:cpu|ram|gpu|vram|battery|disk|storage)\s+"
        r"(?:usage|load|percent|percentage|level|status|space|free|remaining|temp|temperature|health)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:check|show|get|what(?:'s|\s+is)|how\s+much)\s+(?:is\s+)?(?:the\s+|my\s+)?"
        r"(?:cpu|ram|battery|disk\s+space|free\s+space|gpu|vram|volume|brightness|active\s+windows?|open\s+windows?|running\s+processes)\b",
        re.I,
    ),
    re.compile(r"\b(?:list|show)\s+(?:open|active|running)\s+(?:windows|apps|applications|processes)\b", re.I),
)

# Questions that discuss hardware concepts or request code should stay on the main LLM.
_NON_PC_EXCLUSIONS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:write|create|generate|build|implement|debug|fix)\s+(?:a\s+|an\s+|the\s+)?(?:python|js|javascript|typescript|bash|powershell|code|script|function|class|test)\b", re.I),
    re.compile(r"\b(?:explain|define|compare|difference\s+between|tutorial|interview|how\s+does|what\s+is\s+a|what\s+are)\b", re.I),
    re.compile(r"\b(?:in\s+python|in\s+react|in\s+sql|api\s+design|pytest)\b", re.I),
)


def classify_pc_intent(message: str) -> tuple[bool, bool]:
    """Return (should_route, is_explicit) for a user chat message."""
    text = (message or "").strip()
    if not text:
        return False, False

    if any(p.search(text) for p in _EXPLICIT_PC_PATTERNS):
        return True, True

    if any(p.search(text) for p in _NON_PC_EXCLUSIONS):
        return False, False

    if any(p.search(text) for p in _IMPLICIT_PC_PATTERNS):
        return True, False

    return False, False


def should_route_to_pc_agent(message: str) -> bool:
    """Convenience predicate returning True when Command chat should route to john-pc (:8787)."""
    should_route, _ = classify_pc_intent(message)
    return should_route


async def query_pc_agent(message: str) -> tuple[str, str, str]:
    """Forward a chat prompt to john-pc (:8787) via the shared bridge proxy.

    Returns (reply_text, provider_label, model_label).
    Raises HTTPException(503) if the bridge is offline or upstream fails.
    """
    data = await pc_agent._proxy(
        "POST",
        "/api/chat",
        json_body={"message": message.strip()},
        timeout=120.0,
    )
    reply_text = str(data.get("reply") or "").strip()
    if not reply_text:
        raise HTTPException(status_code=502, detail="JOHN PC Agent returned an empty reply.")
    backend = str(data.get("backend") or "local").strip().lower()
    model_label = f"pc-agent/{backend}"
    return reply_text, "john-pc", model_label
