"""Ollama local model adapter."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.config import get_settings
from app.models.base import AdapterHealth, BaseModelAdapter, ModelAdapterError, ModelResponse


class OllamaAdapter(BaseModelAdapter):
    provider_id = "ollama"

    def __init__(self, base_url: str | None = None, timeout: float = 60.0) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_url).rstrip("/")
        self.timeout = timeout

    async def health(self) -> AdapterHealth:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                ver_res = await client.get(f"{self.base_url}/api/version")
                tags_res = await client.get(f"{self.base_url}/api/tags")
        except httpx.RequestError as exc:
            return AdapterHealth(
                reachable=False,
                provider=self.provider_id,
                url=self.base_url,
                version=None,
                installed_models=[],
                error=f"Ollama unreachable at {self.base_url}: {exc}",
            )

        version = ver_res.json().get("version") if ver_res.status_code == 200 else None
        models: list[str] = []
        if tags_res.status_code == 200:
            models = [m["name"] for m in tags_res.json().get("models", []) if m.get("name")]

        return AdapterHealth(
            reachable=True,
            provider=self.provider_id,
            url=self.base_url,
            version=version,
            installed_models=models,
        )

    async def unload(self, model_name: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": model_name, "prompt": "", "keep_alive": 0},
                )
            return res.status_code == 200
        except httpx.RequestError:
            return False

    async def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        num_ctx: int = 4096,
    ) -> ModelResponse:
        started = time.perf_counter()
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"num_ctx": num_ctx},
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.RequestError as exc:
            raise ModelAdapterError(f"Ollama chat failed: {exc}") from exc

        if res.status_code >= 400:
            raise ModelAdapterError(f"Ollama error ({res.status_code}): {res.text[:250]}")

        text = res.json().get("message", {}).get("content", "").strip()
        if not text:
            raise ModelAdapterError("Ollama returned an empty response.")
        elapsed = int((time.perf_counter() - started) * 1000)
        return ModelResponse(model=model, provider=self.provider_id, content=text, latency_ms=elapsed)
