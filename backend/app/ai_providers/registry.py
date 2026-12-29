"""Provider registry factory."""

from __future__ import annotations

from app.ai_providers.base import BaseAIProvider, ProviderInfo
from app.ai_providers.gemini import GeminiProvider
from app.ai_providers.local_status import LocalStatusProvider
from app.ai_providers.openai_provider import OpenAIProvider
from app.ai_providers.openrouter import OpenRouterProvider

_PROVIDERS: dict[str, BaseAIProvider] = {
    "gemini": GeminiProvider(),
    "openai": OpenAIProvider(),
    "openrouter": OpenRouterProvider(),
    "local_status": LocalStatusProvider(),
}


def get_provider(provider_id: str) -> BaseAIProvider | None:
    return _PROVIDERS.get(provider_id.lower().strip())


def list_provider_info(disabled_ids: set[str] | None = None) -> list[ProviderInfo]:
    disabled = disabled_ids or set()
    return [
        provider.info(enabled=provider.provider_id not in disabled)
        for provider in _PROVIDERS.values()
    ]
