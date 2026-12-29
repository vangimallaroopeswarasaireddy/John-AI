"""Hybrid local-first Model Router respecting explicit cloud_enabled privacy controls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.config import get_settings
from app.models.manager import ModelManager, model_manager

TaskType = Literal["reasoning", "coding", "vision", "embedding"]
PrivacyLevel = Literal["local_only", "cloud_allowed"]


@dataclass(frozen=True)
class RoutingDecision:
    provider: str
    model: str
    task_type: TaskType
    privacy_level: PrivacyLevel
    reason: str


class ModelRouter:
    def __init__(self, manager: ModelManager | None = None) -> None:
        self._manager = manager or model_manager

    def route(
        self,
        task_type: TaskType = "reasoning",
        privacy_level: PrivacyLevel = "local_only",
        prefer_cloud: bool = False,
    ) -> RoutingDecision:
        settings = get_settings()

        # Never silently route private data to a cloud provider
        if prefer_cloud and privacy_level == "cloud_allowed" and settings.cloud_enabled:
            provider = settings.cloud_provider.strip().lower()
            model_map = {
                "gemini": settings.cloud_gemini_model,
                "openai": settings.cloud_openai_model,
                "openrouter": settings.cloud_openrouter_model,
            }
            return RoutingDecision(
                provider=provider if provider in model_map else "gemini",
                model=model_map.get(provider, settings.cloud_gemini_model),
                task_type=task_type,
                privacy_level=privacy_level,
                reason=f"Explicit cloud_enabled=true and privacy_level=cloud_allowed -> {provider}.",
            )

        selected_model = self._manager.get_model_for_role(task_type)
        reason = "Local-first Ollama routing."
        if prefer_cloud and not settings.cloud_enabled:
            reason = "Cloud routing denied (cloud_enabled=false); staying local on Ollama."
        elif prefer_cloud and privacy_level == "local_only":
            reason = "Cloud routing denied (privacy_level=local_only); staying local on Ollama."

        return RoutingDecision(
            provider="ollama",
            model=selected_model,
            task_type=task_type,
            privacy_level=privacy_level,
            reason=reason,
        )


model_router = ModelRouter()
