"""Explicit offline diagnostic mode provider when no external API key is configured."""

from __future__ import annotations

import platform
from datetime import datetime, timezone

from app.ai_providers.base import BaseAIProvider, ProviderMessage


class LocalStatusProvider(BaseAIProvider):
    provider_id = "local_status"
    display_name = "Local Diagnostics (No API Key)"
    env_var_name = ""
    endpoint = "local://diagnostics"
    auth_header = "none"
    description = (
        "Offline diagnostic mode for verifying JOHN's UI, voice, history, and tool registry "
        "without external API credentials. Clearly labeled and never pretends to be a live LLM."
    )

    def is_configured(self) -> bool:
        return True

    def default_model(self) -> str:
        return "john-diagnostics-v1"

    def available_models(self) -> list[str]:
        return ["john-diagnostics-v1"]

    async def generate(
        self,
        messages: list[ProviderMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> str:
        last_user = next(
            (m.content.strip() for m in reversed(messages) if m.role == "user"),
            "",
        )
        lower = last_user.lower()
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        if any(k in lower for k in ("status", "system", "diagnostic", "health")):
            return (
                f"[Offline Diagnostics Mode — No external LLM key configured]\n"
                f"Backend online at {now_str}. Host OS: {platform.system()} {platform.release()}. "
                f"Conversation persistence, auth, memory, and the permission-gated tool registry are active. "
                f"Configure GEMINI_API_KEY, OPENAI_API_KEY, or OPENROUTER_API_KEY in `.env` for live AI reasoning."
            )

        if any(k in lower for k in ("hello", "hi", "hey", "john")):
            return (
                "At your service. JOHN is currently running in **Local Diagnostics Mode** because no external "
                "AI provider key is configured yet.\n\n"
                "You can test conversation history, voice input/output, memory storage, and settings right now. "
                "To enable live multi-turn reasoning, add `GEMINI_API_KEY`, `OPENAI_API_KEY`, or "
                "`OPENROUTER_API_KEY` to `backend/.env` and select that provider in Settings."
            )

        return (
            f"[Local Diagnostics Mode] Received your message: \"{last_user[:180]}\".\n\n"
            "No external LLM API key is configured, so this response is generated locally to avoid fabricating "
            "AI output. Add `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `OPENROUTER_API_KEY` to `.env`, restart the "
            "backend, and switch to that provider in Settings."
        )
