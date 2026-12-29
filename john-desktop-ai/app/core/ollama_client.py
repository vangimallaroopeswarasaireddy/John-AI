"""Async Ollama REST API client with timeouts and VRAM-safe sequential model helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from app.config import get_settings


class OllamaError(RuntimeError):
    """Raised when Ollama is unreachable or returns an error."""


@dataclass(frozen=True)
class OllamaStatus:
    reachable: bool
    url: str
    version: str | None
    installed_models: list[str]
    error: str | None = None


class OllamaClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_url).rstrip("/")
        self.timeout = timeout or settings.ollama_timeout_seconds

    async def get_status(self) -> OllamaStatus:
        """Probe Ollama availability, version, and installed models without fabricating state."""
        try:
            async with httpx.AsyncClient(timeout=min(self.timeout, 5.0)) as client:
                ver_res = await client.get(f"{self.base_url}/api/version")
                tags_res = await client.get(f"{self.base_url}/api/tags")
        except httpx.RequestError as exc:
            return OllamaStatus(
                reachable=False,
                url=self.base_url,
                version=None,
                installed_models=[],
                error=f"Ollama is not reachable at {self.base_url}: {exc}",
            )

        version: str | None = None
        if ver_res.status_code == 200:
            version = ver_res.json().get("version")

        models: list[str] = []
        if tags_res.status_code == 200:
            raw_models = tags_res.json().get("models", [])
            models = [m.get("name", "") for m in raw_models if m.get("name")]

        return OllamaStatus(
            reachable=True,
            url=self.base_url,
            version=version,
            installed_models=models,
        )

    async def unload_model(self, model_name: str) -> bool:
        """Ask Ollama to unload a model from VRAM (keep_alive=0) before loading another."""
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
        num_ctx: int | None = None,
    ) -> str:
        settings = get_settings()
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx": num_ctx or settings.ollama_context_length,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.RequestError as exc:
            raise OllamaError(f"Ollama chat failed: {exc}") from exc

        if res.status_code >= 400:
            raise OllamaError(f"Ollama error ({res.status_code}): {res.text[:250]}")

        data = res.json()
        content = data.get("message", {}).get("content", "").strip()
        if not content:
            raise OllamaError("Ollama returned an empty response.")
        return content
