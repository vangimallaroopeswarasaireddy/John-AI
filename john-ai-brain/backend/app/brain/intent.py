"""Fast deterministic intent classifier used before routing to a local model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

IntentType = Literal[
    "chat",
    "computer_action",
    "coding",
    "vision",
    "knowledge_search",
    "memory_command",
]


@dataclass(frozen=True)
class IntentResult:
    intent: IntentType
    recommended_task_type: Literal["reasoning", "coding", "vision", "embedding"]
    confidence: float


def classify_intent(text: str) -> IntentResult:
    lower = text.strip().lower()

    if any(k in lower for k in ("screenshot", "screen", "image", "picture", "ocr", "what is open")):
        return IntentResult("vision", "vision", 0.85)
    if any(k in lower for k in ("open notepad", "open vs code", "launch ", "click ", "type ", "run app")):
        return IntentResult("computer_action", "reasoning", 0.9)
    if any(k in lower for k in ("remember ", "forget ", "save memory", "my preference")):
        return IntentResult("memory_command", "reasoning", 0.85)
    if any(k in lower for k in ("search my docs", "find in document", "knowledge base", "index pdf")):
        return IntentResult("knowledge_search", "embedding", 0.8)
    if any(k in lower for k in ("python", "typescript", "debug", "refactor", "code", "function", "bug")):
        return IntentResult("coding", "coding", 0.82)
    return IntentResult("chat", "reasoning", 0.75)
