"""OpenAI Chat Completions REST API adapter.

Strictly reads ONLY OPENAI_API_KEY and rejects OpenRouter (sk-or-...) keys without sending them.
"""

from __future__ import annotations

import httpx

from app.ai_providers.base import BaseAIProvider, ProviderError, ProviderMessage, redact_secrets
from app.config import get_settings


class OpenAIProvider(BaseAIProvider):
    provider_id = "openai"
    display_name = "OpenAI"
    description = "OpenAI Chat Completions adapter."
    env_var_name = "OPENAI_API_KEY"
    endpoint = "https://api.openai.com/v1/chat/completions"
    auth_header = "Authorization: Bearer"

    def _api_key(self) -> str:
        return get_settings().openai_api_key.strip()

    def key_format_status(self) -> tuple[bool, str]:
        key = self._api_key()
        if not key:
            return True, ""
        if key.startswith("sk-or-"):
            return (
                False,
                "OPENAI_API_KEY contains an OpenRouter key (sk-or-...). "
                "It will NOT be sent to api.openai.com. Remove it from Windows/env vars "
                "and place an OpenAI key (sk-proj-...) in OPENAI_API_KEY.",
            )
        if key.startswith("AIza"):
            return (
                False,
                "OPENAI_API_KEY appears to contain a Google Gemini key, not an OpenAI key.",
            )
        return True, ""

    def is_configured(self) -> bool:
        key = self._api_key()
        ok, _ = self.key_format_status()
        return bool(key) and ok

    def default_model(self) -> str:
        return get_settings().default_openai_model

    def available_models(self) -> list[str]:
        return ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"]

    async def generate(
        self,
        messages: list[ProviderMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> str:
        api_key = self._api_key()
        if get_settings().john_strict_local_only:
            raise ProviderError("Blocked: JOHN_STRICT_LOCAL_ONLY=true prevents sending data to OpenAI.")
        if not api_key:
            raise ProviderError(
                "OpenAI API key is not configured. Set OPENAI_API_KEY in .env."
            )
        fmt_ok, fmt_issue = self.key_format_status()
        if not fmt_ok:
            raise ProviderError(fmt_issue)

        target_model = model or self.default_model()
        payload = {
            "model": target_model,
            "temperature": temperature,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.post(self.endpoint, headers=headers, json=payload)
        except httpx.RequestError as exc:
            raise ProviderError(redact_secrets(f"OpenAI request failed: {exc}")) from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"OpenAI API error ({response.status_code}): {redact_secrets(response.text[:300])}"
            )

        data = response.json()
        try:
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("OpenAI returned an unexpected response payload.") from exc
        if not text:
            raise ProviderError("OpenAI returned an empty response.")
        return text
