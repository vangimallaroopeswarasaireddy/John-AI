"""OpenRouter REST API adapter.

Strictly reads ONLY OPENROUTER_API_KEY — never reads OPENAI_API_KEY or GEMINI_API_KEY.
"""

from __future__ import annotations

import httpx

from app.ai_providers.base import BaseAIProvider, ProviderError, ProviderMessage, redact_secrets
from app.config import get_settings


class OpenRouterProvider(BaseAIProvider):
    provider_id = "openrouter"
    display_name = "OpenRouter"
    description = "OpenRouter multi-model gateway adapter."
    env_var_name = "OPENROUTER_API_KEY"
    endpoint = "https://openrouter.ai/api/v1/chat/completions"
    auth_header = "Authorization: Bearer"

    def _api_key(self) -> str:
        return get_settings().openrouter_api_key.strip()

    def key_format_status(self) -> tuple[bool, str]:
        key = self._api_key()
        if not key:
            return True, ""
        if not key.startswith("sk-or-"):
            return (
                False,
                "OPENROUTER_API_KEY must start with 'sk-or-'. "
                "Do not place an OpenAI or Gemini key in OPENROUTER_API_KEY.",
            )
        return True, ""

    def is_configured(self) -> bool:
        key = self._api_key()
        ok, _ = self.key_format_status()
        return bool(key) and ok

    def default_model(self) -> str:
        return get_settings().default_openrouter_model

    def available_models(self) -> list[str]:
        return [
            "openai/gpt-4o-mini",
            "google/gemini-2.5-flash",
            "anthropic/claude-3.5-sonnet",
        ]

    async def generate(
        self,
        messages: list[ProviderMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> str:
        api_key = self._api_key()
        if get_settings().john_strict_local_only:
            raise ProviderError("Blocked: JOHN_STRICT_LOCAL_ONLY=true prevents sending data to OpenRouter.")
        if not api_key:
            raise ProviderError(
                "OpenRouter API key is not configured. Set OPENROUTER_API_KEY in .env."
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
            raise ProviderError(redact_secrets(f"OpenRouter request failed: {exc}")) from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"OpenRouter API error ({response.status_code}): {redact_secrets(response.text[:300])}"
            )

        data = response.json()
        try:
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("OpenRouter returned an unexpected response payload.") from exc
        if not text:
            raise ProviderError("OpenRouter returned an empty response.")
        return text
