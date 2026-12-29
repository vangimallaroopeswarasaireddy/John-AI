"""Typed registry and classifier for the 10 JOHN AI operating modes.

All modes share configured model providers without requiring 10 separate models.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Literal

AIModeId = Literal[
    "auto",
    "fast",
    "thinking",
    "research",
    "coding",
    "voice",
    "vision",
    "learning",
    "agent",
    "offline",
]


@dataclass(frozen=True)
class AIModeSpec:
    id: AIModeId
    label: str
    description: str
    temperature: float
    prefer_offline: bool
    system_instruction: str


AI_MODES: dict[AIModeId, AIModeSpec] = {
    "auto": AIModeSpec(
        id="auto",
        label="Auto",
        description="Automatically selects the optimal mode based on your request.",
        temperature=0.6,
        prefer_offline=False,
        system_instruction="",
    ),
    "fast": AIModeSpec(
        id="fast",
        label="Fast",
        description="Direct, low-latency, concise responses.",
        temperature=0.3,
        prefer_offline=False,
        system_instruction=(
            "Mode: FAST. Give the shortest accurate, actionable answer possible. "
            "Skip preamble and filler."
        ),
    ),
    "thinking": AIModeSpec(
        id="thinking",
        label="Thinking",
        description="Careful multi-step analytical reasoning and edge-case checks.",
        temperature=0.4,
        prefer_offline=False,
        system_instruction=(
            "Mode: THINKING. Break the problem down step by step, verify assumptions and edge cases, "
            "state uncertainty explicitly, then present a crisp final conclusion."
        ),
    ),
    "research": AIModeSpec(
        id="research",
        label="Research",
        description="Evidence-first synthesis distinguishing verified facts from unknowns.",
        temperature=0.3,
        prefer_offline=False,
        system_instruction=(
            "Mode: RESEARCH. Be rigorously factual. Never invent URLs, papers, dates, or citations. "
            "Clearly separate known facts, assumptions, and what requires live web verification."
        ),
    ),
    "coding": AIModeSpec(
        id="coding",
        label="Coding",
        description="Secure, typed software engineering, debugging, and tests.",
        temperature=0.25,
        prefer_offline=False,
        system_instruction=(
            "Mode: CODING. Write clean, modular, type-safe, secure code. Highlight risks, "
            "edge cases, and concise verification tests. Never suggest unsafe shell execution."
        ),
    ),
    "voice": AIModeSpec(
        id="voice",
        label="Voice",
        description="Natural, conversational sentences optimized for speech playback.",
        temperature=0.5,
        prefer_offline=False,
        system_instruction=(
            "Mode: VOICE. Write short, natural spoken sentences suitable for text-to-speech. "
            "Avoid markdown tables, raw URLs, or dense code blocks unless explicitly requested."
        ),
    ),
    "vision": AIModeSpec(
        id="vision",
        label="Vision",
        description="Image, screenshot, OCR, and document understanding workflow.",
        temperature=0.3,
        prefer_offline=False,
        system_instruction=(
            "Mode: VISION. Focus on visual inspection, layout, OCR text, and chart interpretation. "
            "If no image or screenshot was provided, explicitly ask the user to attach one before analyzing."
        ),
    ),
    "learning": AIModeSpec(
        id="learning",
        label="Learning",
        description="Tutor-style explanations, examples, and comprehension checks.",
        temperature=0.55,
        prefer_offline=False,
        system_instruction=(
            "Mode: LEARNING. Teach clearly from first principles using simple analogies, "
            "a concrete example, and one short practice question or takeaway."
        ),
    ),
    "agent": AIModeSpec(
        id="agent",
        label="Agent",
        description="Structured multi-step planning with explicit permission boundaries.",
        temperature=0.3,
        prefer_offline=False,
        system_instruction=(
            "Mode: AGENT. Produce a clear, numbered execution plan indicating required permissions, "
            "risk levels, and verification checks. Never claim an external or OS action ran unless verified by a tool result."
        ),
    ),
    "offline": AIModeSpec(
        id="offline",
        label="Offline",
        description="Zero cloud calls — stays strictly on local diagnostics / offline engine.",
        temperature=0.2,
        prefer_offline=True,
        system_instruction=(
            "Mode: OFFLINE. Operate strictly without external cloud API calls."
        ),
    ),
}

_CODING_RE = re.compile(
    r"(?i)\b(code|python|typescript|javascript|react|fastapi|sql|bug|error|traceback|debug|refactor|api|function|class|pytest|git|docker|regex|algorithm)\b"
)
_RESEARCH_RE = re.compile(
    r"(?i)\b(research|compare|paper|source|citation|benchmark|latest|documentation|study|report|evidence)\b"
)
_THINKING_RE = re.compile(
    r"(?i)\b(why|analyze|analyse|architect|architecture|trade[- ]?off|prove|reason|step[- ]?by[- ]?step|design|strategy)\b"
)
_VISION_RE = re.compile(
    r"(?i)\b(screenshot|image|photo|camera|ocr|diagram|chart|picture|scan)\b"
)
_LEARNING_RE = re.compile(
    r"(?i)\b(explain|teach|learn|tutorial|quiz|beginner|difference between|how does|meaning of)\b"
)
_AGENT_RE = re.compile(
    r"(?i)\b(open |launch |automate|workflow|create a plan|execute|schedule|remind me|search files)\b"
)


def list_modes() -> list[dict[str, Any]]:
    return [asdict(spec) for spec in AI_MODES.values()]


def classify_auto_mode(message: str) -> AIModeId:
    """Deterministically infer the best operating mode when 'auto' is selected."""
    text = message.strip()
    if not text:
        return "fast"
    if _VISION_RE.search(text):
        return "vision"
    if _CODING_RE.search(text):
        return "coding"
    if _AGENT_RE.search(text):
        return "agent"
    if _RESEARCH_RE.search(text):
        return "research"
    if _LEARNING_RE.search(text):
        return "learning"
    if _THINKING_RE.search(text) or len(text) > 220:
        return "thinking"
    return "fast"


def resolve_mode(requested_mode: str | None, message: str) -> AIModeSpec:
    normalized = (requested_mode or "auto").strip().lower()
    if normalized not in AI_MODES:
        raise ValueError(
            f"Unknown AI mode '{requested_mode}'. Valid modes: {sorted(AI_MODES.keys())}"
        )
    if normalized == "auto":
        return AI_MODES[classify_auto_mode(message)]
    return AI_MODES[normalized]  # type: ignore[index]
