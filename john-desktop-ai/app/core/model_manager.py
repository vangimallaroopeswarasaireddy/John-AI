"""Sequential VRAM-safe Model Manager for john Desktop AI (16 GB RAM / 6 GB VRAM)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import get_settings
from app.core.ollama_client import OllamaClient, OllamaError


@dataclass
class ModelRegistryState:
    ollama_reachable: bool
    ollama_version: str | None
    installed_models: list[str]
    vision_model: str
    reasoning_model: str
    active_loaded_model: str | None
    context_length: int
    sequential_loading_only: bool = True
    error: str | None = None
    last_switch_note: str | None = field(default=None)


class ModelManager:
    """Coordinates model selection and guarantees at most one 4B model is loaded at a time."""

    def __init__(self, client: OllamaClient | None = None) -> None:
        self._client = client or OllamaClient()
        self._lock = asyncio.Lock()
        self._active_loaded_model: str | None = None
        self._roles: dict[str, str] = {}
        self._last_switch_note: str | None = None

    def get_role_model(self, role: str) -> str:
        settings = get_settings()
        if role in self._roles:
            return self._roles[role]
        return settings.vision_model if role == "vision" else settings.reasoning_model

    def set_role_model(self, role: str, model: str) -> str:
        if role not in ("vision", "reasoning"):
            raise ValueError(f"Unsupported model role: {role}")
        cleaned = model.strip()
        if not cleaned:
            raise ValueError("Model identifier cannot be empty.")
        self._roles[role] = cleaned
        return cleaned

    @property
    def active_loaded_model(self) -> str | None:
        return self._active_loaded_model

    async def get_state(self) -> ModelRegistryState:
        settings = get_settings()
        status = await self._client.get_status()
        return ModelRegistryState(
            ollama_reachable=status.reachable,
            ollama_version=status.version,
            installed_models=status.installed_models,
            vision_model=self.get_role_model("vision"),
            reasoning_model=self.get_role_model("reasoning"),
            active_loaded_model=self._active_loaded_model,
            context_length=settings.ollama_context_length,
            error=status.error,
            last_switch_note=self._last_switch_note,
        )

    async def prepare_model(self, target_model: str) -> None:
        """Unload the previously loaded model before activating a different model."""
        if self._active_loaded_model and self._active_loaded_model != target_model:
            prev = self._active_loaded_model
            unloaded = await self._client.unload_model(prev)
            self._last_switch_note = (
                f"Unloaded {prev} before switching to {target_model} (ok={unloaded})."
            )
            self._active_loaded_model = None
        self._active_loaded_model = target_model

    async def unload_active(self) -> dict[str, Any]:
        async with self._lock:
            if not self._active_loaded_model:
                return {"unloaded": False, "model": None, "note": "No active model tracked."}
            model = self._active_loaded_model
            ok = await self._client.unload_model(model)
            self._active_loaded_model = None
            self._last_switch_note = f"Manually unloaded {model} (ok={ok})."
            return {"unloaded": ok, "model": model}

    async def chat_with_role(
        self,
        role: str,
        messages: list[dict[str, Any]],
        *,
        model_override: str | None = None,
    ) -> tuple[str, str]:
        target_model = (model_override or self.get_role_model(role)).strip()
        async with self._lock:
            await self.prepare_model(target_model)
            try:
                reply = await self._client.chat(target_model, messages)
            except OllamaError:
                self._active_loaded_model = None
                raise
            return reply, target_model

    async def pull_model(self, model_name: str) -> dict[str, Any]:
        """Request Ollama to download a model explicitly."""
        settings = get_settings()
        url = f"{self._client.base_url}/api/pull"
        try:
            async with httpx.AsyncClient(timeout=max(settings.ollama_timeout_seconds, 120.0)) as client:
                res = await client.post(url, json={"name": model_name, "stream": False})
        except httpx.RequestError as exc:
            raise OllamaError(f"Failed to contact Ollama for pull: {exc}") from exc
        if res.status_code >= 400:
            raise OllamaError(f"Ollama pull error ({res.status_code}): {res.text[:250]}")
        return {"model": model_name, "status": "pulled", "detail": res.json()}


model_manager = ModelManager()
