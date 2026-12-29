"""Centralized configuration for JOHN AI backend."""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    john_env: str = Field(default="development")
    john_host: str = Field(default="127.0.0.1")
    john_port: int = Field(default=8000)
    john_debug: bool = Field(default=False)
    john_strict_local_only: bool = Field(default=False)

    john_secret_key: str = Field(
        default="dev-only-insecure-secret-key-change-before-production-john-ai-2026",
        repr=False,
    )
    john_access_token_minutes: int = Field(default=15, ge=5, le=120)
    john_refresh_token_days: int = Field(default=14, ge=1, le=90)
    john_allow_registration: bool = Field(default=True)
    google_client_id: str = Field(default="")

    john_cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,tauri://localhost,http://tauri.localhost"
    )

    database_url: str = Field(default="sqlite:///./john_ai.db")

    default_ai_provider: str = Field(default="gemini")
    default_gemini_model: str = Field(default="gemini-2.5-flash")
    default_openai_model: str = Field(default="gpt-4o-mini")
    default_openrouter_model: str = Field(default="openai/gpt-4o-mini")

    gemini_api_key: str = Field(default="", repr=False)
    openai_api_key: str = Field(default="", repr=False)
    openrouter_api_key: str = Field(default="", repr=False)

    windows_agent_url: str = Field(default="http://127.0.0.1:8765")
    windows_agent_token: str = Field(default="", repr=False)
    john_approved_dirs: str = Field(default="")
    john_notes_dir: str = Field(default="")

    whisper_model: str = Field(default="base")
    piper_voice_path: str = Field(default="")

    rate_limit_requests_per_minute: int = Field(default=60, ge=10, le=600)
    auth_rate_limit_per_minute: int = Field(default=20, ge=5, le=120)

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.john_cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.john_env.lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
