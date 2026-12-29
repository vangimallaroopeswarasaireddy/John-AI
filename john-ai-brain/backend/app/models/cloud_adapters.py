"""Optional hybrid cloud adapters (Gemini, OpenAI, OpenRouter).

Strictly gated behind CLOUD_ENABLED=true and explicit privacy_level='cloud_allowed'.
API keys remain server-side in environment variables and are never logged or exposed.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.config import get_settings
from app.models.base import AdapterHealth, BaseModelAdapter, ModelAdapterError, ModelResponse


class GeminiCloudAdapter(BaseModelAdapter):
    provider_id = "gemini"

    def _key(self) -> str:
        return get_settings().gemini_api_key.strip()

    async def health(self) -> AdapterHealth:
        settings = get_settings()
        return AdapterHealth(
            reachable=bool(self._key()) and settings.cloud_enabled,
            provider=self.provider_id,
            url="https://generativelanguage.googleapis.com",
            version="v1beta",
            installed_models=[settings.cloud_gemini_model] if self._key() else [],
            error=None if self._key() else "GEMINI_API_KEY not set.",
        )

    async def unload(self, model_name: str) -> bool:
        _ = model_name
        return True

    async def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        num_ctx: int = 4096,
    ) -> ModelResponse:
        _ = num_ctx
        settings = get_settings()
        if not settings.cloud_enabled:
            raise ModelAdapterError("Cloud inference is disabled (CLOUD_ENABLED=false).")
        api_key = self._key()
        if not api_key:
            raise ModelAdapterError("GEMINI_API_KEY is not configured.")

        target = model or settings.cloud_gemini_model
        system_parts = [str(m.get("content", "")) for m in messages if m.get("role") == "system"]
        contents = []
        for m in messages:
            if m.get("role") == "system":
                continue
            role = "model" if m.get("role") == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": str(m.get("content", ""))}]})

        payload: dict[str, Any] = {"contents": contents}
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{target}:generateContent"
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                res = await client.post(url, params={"key": api_key}, json=payload)
        except httpx.RequestError as exc:
            raise ModelAdapterError(f"Gemini request failed: {exc}") from exc

        if res.status_code >= 400:
            raise ModelAdapterError(f"Gemini API error ({res.status_code}): {res.text[:250]}")

        try:
            parts = res.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelAdapterError("Gemini returned an unexpected response payload.") from exc
        if not text:
            raise ModelAdapterError("Gemini returned an empty response.")
        return ModelResponse(
            model=target,
            provider=self.provider_id,
            content=text,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


class OpenAICompatibleCloudAdapter(BaseModelAdapter):
    def __init__(self, provider_id: str, endpoint_url: str) -> None:
        self.provider_id = provider_id
        self._endpoint_url = endpoint_url

    def _key(self) -> str:
        s = get_settings()
        return s.openai_api_key.strip() if self.provider_id == "openai" else s.openrouter_api_key.strip()

    def _default_model(self) -> str:
        s = get_settings()
        return s.cloud_openai_model if self.provider_id == "openai" else s.cloud_openrouter_model

    async def health(self) -> AdapterHealth:
        settings = get_settings()
        return AdapterHealth(
            reachable=bool(self._key()) and settings.cloud_enabled,
            provider=self.provider_id,
            url=self._endpoint_url,
            version="v1",
            installed_models=[self._default_model()] if self._key() else [],
            error=None if self._key() else f"{self.provider_id.upper()}_API_KEY not set.",
        )

    async def unload(self, model_name: str) -> bool:
        _ = model_name
        return True

    async def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        num_ctx: int = 4096,
    ) -> ModelResponse:
        _ = num_ctx
        settings = get_settings()
        if not settings.cloud_enabled:
            raise ModelAdapterError("Cloud inference is disabled (CLOUD_ENABLED=false).")
        api_key = self._key()
        if not api_key:
            raise ModelAdapterError(f"{self.provider_id.upper()}_API_KEY is not configured.")

        target = model or self._default_model()
        payload = {
            "model": target,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                res = await client.post(self._endpoint_url, headers=headers, json=payload)
        except httpx.RequestError as exc:
            raise ModelAdapterError(f"{self.provider_id} request failed: {exc}") from exc

        if res.status_code >= 400:
            raise ModelAdapterError(f"{self.provider_id} API error ({res.status_code}): {res.text[:250]}")
        try:
            text = res.json()["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelAdapterError(f"{self.provider_id} returned an unexpected payload.") from exc
        if not text:
            raise ModelAdapterError(f"{self.provider_id} returned an empty response.")
        return ModelResponse(
            model=target,
            provider=self.provider_id,
            content=text,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


_CLOUD_ADAPTERS: dict[str, BaseModelAdapter] = {
    "gemini": GeminiCloudAdapter(),
    "openai": OpenAICompatibleCloudAdapter("openai", "https://api.openai.com/v1/chat/completions"),
    "openrouter": OpenAICompatibleCloudAdapter("openrouter", "https://openrouter.ai/api/v1/chat/completions"),
}


def get_cloud_adapter(provider_id: str) -> BaseModelAdapter | None:
    return _CLOUD_ADAPTERS.get(provider_id.strip().lower())


def list_cloud_providers() -> list[dict[str, Any]]:
    s = get_settings()
    return [
        {
            "id": "gemini",
            "configured": bool(s.gemini_api_key.strip()),
            "default_model": s.cloud_gemini_model,
            "active_enabled": s.cloud_enabled,
        },
        {
            "id": "openai",
            "configured": bool(s.openai_api_key.strip()),
            "default_model": s.cloud_openai_model,
            "active_enabled": s.cloud_enabled,
        },
        {
            "id": "openrouter",
            "configured": bool(s.openrouter_api_key.strip()),
            "default_model": s.cloud_openrouter_model,
            "active_enabled": s.cloud_enabled,
        },
    ]
