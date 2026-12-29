"""Base interface and secret-redaction helpers for all JOHN AI model provider adapters."""

from __future__ import annotations

import os
import re
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"sk-or-v1-[A-Za-z0-9_*-]+"),
    re.compile(r"sk-[A-Za-z0-9_*-]{8,}"),
    re.compile(r"AIza[A-Za-z0-9_*-]{10,}"),
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=*-]+"),
    re.compile(r"(?i)(key=)[A-Za-z0-9._~+/=*-]+"),
)


def redact_secrets(text: str) -> str:
    """Remove API keys or bearer tokens from upstream error messages before returning or logging."""
    cleaned = text
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub(
            lambda m: (m.group(1) + "[REDACTED]") if m.lastindex else "[REDACTED]",
            cleaned,
        )
    return cleaned


def inspect_env_key_source(env_var_name: str) -> tuple[str, bool]:
    """Return (source, env_overrides_dotenv) WITHOUT ever reading or exposing key values."""
    if not env_var_name:
        return "builtin", False

    proc_val = os.environ.get(env_var_name, "").strip()
    dotenv_val = ""
    for candidate in (Path(".env"), Path("../.env")):
        if not candidate.exists():
            continue
        try:
            for line in candidate.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                k, v = stripped.split("=", 1)
                if k.strip().upper() == env_var_name.upper():
                    val = v.strip().strip('"').strip("'")
                    if val:
                        dotenv_val = val
                    break
        except OSError:
            pass
        if dotenv_val:
            break

    if proc_val:
        overrides = bool(dotenv_val) and (proc_val != dotenv_val)
        return "env", overrides
    if dotenv_val:
        return ".env", False
    return "missing", False


@dataclass(frozen=True)
class ProviderMessage:
    role: str  # system | user | assistant
    content: str


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    name: str
    configured: bool
    default_model: str
    models: list[str]
    description: str
    enabled: bool = True
    env_var_name: str = ""
    key_source: str = "missing"  # env | .env | missing | builtin
    env_overrides_dotenv: bool = False
    key_format_valid: bool = True
    format_issue: str = ""
    endpoint: str = ""
    auth_header: str = ""


@dataclass(frozen=True)
class ProviderHealthResult:
    provider: str
    model: str
    ok: bool
    status: str  # ok | unconfigured | invalid_key | disabled | error
    latency_ms: int
    message: str


class ProviderError(RuntimeError):
    """Raised when an AI provider fails or is misconfigured."""


class BaseAIProvider(ABC):
    provider_id: str
    display_name: str
    description: str
    env_var_name: str = ""
    endpoint: str = ""
    auth_header: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    def key_format_status(self) -> tuple[bool, str]:
        """Validate provider-specific key prefix without exposing the key."""
        return True, ""

    @abstractmethod
    def default_model(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def available_models(self) -> list[str]:
        raise NotImplementedError

    def info(self, *, enabled: bool = True) -> ProviderInfo:
        source, overrides = inspect_env_key_source(self.env_var_name)
        fmt_ok, fmt_issue = self.key_format_status()
        return ProviderInfo(
            id=self.provider_id,
            name=self.display_name,
            configured=self.is_configured(),
            default_model=self.default_model(),
            models=self.available_models(),
            description=self.description,
            enabled=enabled,
            env_var_name=self.env_var_name,
            key_source=source,
            env_overrides_dotenv=overrides,
            key_format_valid=fmt_ok,
            format_issue=fmt_issue,
            endpoint=self.endpoint,
            auth_header=self.auth_header,
        )

    @abstractmethod
    async def generate(
        self,
        messages: list[ProviderMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> str:
        raise NotImplementedError

    async def stream(
        self,
        messages: list[ProviderMessage],
        model: str | None = None,
        temperature: float = 0.6,
    ) -> AsyncIterator[str]:
        """Default streaming fallback yields the full generated response in chunks."""
        full_text = await self.generate(messages, model=model, temperature=temperature)
        chunk_size = 28
        for i in range(0, len(full_text), chunk_size):
            yield full_text[i : i + chunk_size]

    async def test_connection(
        self, model: str | None = None, *, enabled: bool = True
    ) -> ProviderHealthResult:
        """Perform a minimal live verification ping without exposing credentials."""
        target_model = model or self.default_model()
        if not enabled:
            return ProviderHealthResult(
                provider=self.provider_id,
                model=target_model,
                ok=False,
                status="disabled",
                latency_ms=0,
                message=f"{self.display_name} is deactivated. Enable it before testing.",
            )

        fmt_ok, fmt_issue = self.key_format_status()
        if not fmt_ok:
            return ProviderHealthResult(
                provider=self.provider_id,
                model=target_model,
                ok=False,
                status="invalid_key",
                latency_ms=0,
                message=fmt_issue,
            )

        if not self.is_configured():
            return ProviderHealthResult(
                provider=self.provider_id,
                model=target_model,
                ok=False,
                status="unconfigured",
                latency_ms=0,
                message=f"No API key configured for {self.display_name}. Set {self.env_var_name} in .env and restart the backend.",
            )

        started = time.perf_counter()
        try:
            reply = await self.generate(
                [ProviderMessage(role="user", content="Reply with only: OK")],
                model=target_model,
                temperature=0.0,
            )
            elapsed = int((time.perf_counter() - started) * 1000)
            preview = redact_secrets(" ".join(reply.strip().split())[:100])
            return ProviderHealthResult(
                provider=self.provider_id,
                model=target_model,
                ok=True,
                status="ok",
                latency_ms=elapsed,
                message=f"Connected successfully. Sample response: {preview}",
            )
        except ProviderError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            return ProviderHealthResult(
                provider=self.provider_id,
                model=target_model,
                ok=False,
                status="error",
                latency_ms=elapsed,
                message=redact_secrets(str(exc))[:280],
            )
        except Exception as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            return ProviderHealthResult(
                provider=self.provider_id,
                model=target_model,
                ok=False,
                status="error",
                latency_ms=elapsed,
                message=redact_secrets(f"Unexpected error: {exc}")[:280],
            )
