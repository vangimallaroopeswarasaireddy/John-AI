"""Google Gemini REST API provider adapter (uses x-goog-api-key header, never URL query keys)."""

from __future__ import annotations

import httpx

from app.ai_providers.base import BaseAIProvider, ProviderError, ProviderMessage, redact_secrets
from app.config import get_settings


class GeminiProvider(BaseAIProvider):
    provider_id = "gemini"
    display_name = "Google Gemini"
    description = "Google Gemini REST adapter supporting fast multi-turn reasoning."
    env_var_name = "GEMINI_API_KEY"
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    auth_header = "x-goog-api-key"

    def _api_key(self) -> str:
        return get_settings().gemini_api_key.strip()

    def key_format_status(self) -> tuple[bool, str]:
        key = self._api_key()
        if not key:
            return True, ""
        if key.startswith("sk-or-") or key.startswith("sk-proj-") or key.startswith("sk-"):
            return (
                False,
                "GEMINI_API_KEY does not appear to be a Google Gemini key. "
                "Set a valid Gemini key from Google AI Studio.",
            )
        return True, ""

    def is_configured(self) -> bool:
        key = self._api_key()
        ok, _ = self.key_format_status()
        return bool(key) and ok

    def default_model(self) -> str:
        return get_settings().default_gemini_model

    def available_models(self) -> list[str]:
        return [
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.0-flash",
        ]

    async def generate(
        self,
        messages: list[ProviderMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> str:
        api_key = self._api_key()
        if get_settings().john_strict_local_only:
            raise ProviderError("Blocked: JOHN_STRICT_LOCAL_ONLY=true prevents sending data to Google Gemini.")
        if not api_key:
            raise ProviderError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in .env."
            )
        fmt_ok, fmt_issue = self.key_format_status()
        if not fmt_ok:
            raise ProviderError(fmt_issue)

        target_model = model or self.default_model()
        system_parts = [m.content for m in messages if m.role == "system"]
        contents = []
        for m in messages:
            if m.role == "system":
                continue
            role = "model" if m.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": m.content}]})

        payload: dict = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if system_parts:
            payload["systemInstruction"] = {
                "parts": [{"text": "\n\n".join(system_parts)}]
            }

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent"
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.RequestError as exc:
            raise ProviderError(redact_secrets(f"Gemini request failed: {exc}")) from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Gemini API error ({response.status_code}): {redact_secrets(response.text[:300])}"
            )

        data = response.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Gemini returned an unexpected response payload.") from exc

        if not text:
            raise ProviderError("Gemini returned an empty response.")
        return text
