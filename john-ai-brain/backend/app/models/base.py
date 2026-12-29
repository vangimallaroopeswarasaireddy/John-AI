"""Provider-independent model adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AdapterHealth:
    reachable: bool
    provider: str
    url: str
    version: str | None
    installed_models: list[str]
    error: str | None = None


@dataclass(frozen=True)
class ModelResponse:
    model: str
    provider: str
    content: str
    latency_ms: int


class ModelAdapterError(RuntimeError):
    """Raised when a model adapter fails or is unreachable."""


class BaseModelAdapter(ABC):
    provider_id: str

    @abstractmethod
    async def health(self) -> AdapterHealth:
        raise NotImplementedError

    @abstractmethod
    async def unload(self, model_name: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        *,
        num_ctx: int = 4096,
    ) -> ModelResponse:
        raise NotImplementedError
