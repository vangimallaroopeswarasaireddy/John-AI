"""VRAM-safe sequential Model Manager for john AI Brain."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Any

from app.config import get_settings
from app.models.base import BaseModelAdapter, ModelResponse
from app.models.ollama_adapter import OllamaAdapter


class ModelManager:
    def __init__(self, adapter: BaseModelAdapter | None = None) -> None:
        self._adapter = adapter or OllamaAdapter()
        self._lock = asyncio.Lock()
        self._active_loaded_model: str | None = None
        self._role_overrides: dict[str, str] = {}

    def get_model_for_role(self, role: str) -> str:
        settings = get_settings()
        if role in self._role_overrides:
            return self._role_overrides[role]
        mapping = {
            "reasoning": settings.reasoning_model,
            "coding": settings.alt_reasoning_model,
            "vision": settings.vision_model,
            "embedding": settings.embed_model,
        }
        return mapping.get(role, settings.reasoning_model)

    def select_model(self, role: str, model: str) -> str:
        if role not in ("reasoning", "coding", "vision", "embedding"):
            raise ValueError(f"Unsupported model role: '{role}'.")
        cleaned = model.strip()
        if not cleaned:
            raise ValueError("Model identifier cannot be empty.")
        self._role_overrides[role] = cleaned
        return cleaned

    @property
    def active_loaded_model(self) -> str | None:
        return self._active_loaded_model

    async def status(self) -> dict[str, Any]:
        settings = get_settings()
        health = await self._adapter.health()
        return {
            **asdict(health),
            "roles": {
                "reasoning": self.get_model_for_role("reasoning"),
                "coding": self.get_model_for_role("coding"),
                "vision": self.get_model_for_role("vision"),
                "embedding": self.get_model_for_role("embedding"),
            },
            "active_loaded_model": self._active_loaded_model,
            "context_length": settings.ollama_context_length,
            "sequential_loading_only": True,
        }

    async def unload_active(self) -> dict[str, Any]:
        async with self._lock:
            if not self._active_loaded_model:
                return {"unloaded": False, "model": None}
            prev = self._active_loaded_model
            ok = await self._adapter.unload(prev)
            self._active_loaded_model = None
            return {"unloaded": ok, "model": prev}

    async def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        provider: str = "ollama",
    ) -> ModelResponse:
        settings = get_settings()
        if provider != "ollama":
            from app.models.cloud_adapters import get_cloud_adapter

            cloud_adapter = get_cloud_adapter(provider)
            if cloud_adapter is None:
                raise ValueError(f"Unknown cloud provider: '{provider}'.")
            return await cloud_adapter.chat(model, messages, num_ctx=settings.ollama_context_length)

        async with self._lock:
            if self._active_loaded_model and self._active_loaded_model != model:
                await self._adapter.unload(self._active_loaded_model)
                self._active_loaded_model = None
            self._active_loaded_model = model
            try:
                return await self._adapter.chat(
                    model,
                    messages,
                    num_ctx=settings.ollama_context_length,
                )
            except Exception:
                self._active_loaded_model = None
                raise


model_manager = ModelManager()
