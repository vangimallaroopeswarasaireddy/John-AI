"""Environment-driven configuration for john Desktop AI."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="john Desktop AI")
    app_env: str = Field(default="development")
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8100)

    # Security defaults
    read_only_mode: bool = Field(default=True)
    max_actions_per_task: int = Field(default=10, ge=1, le=100)

    # Ollama local inference settings (optimized for 16 GB RAM / 6 GB VRAM)
    ollama_url: str = Field(default="http://127.0.0.1:11434")
    vision_model: str = Field(default="gemma3:4b")
    reasoning_model: str = Field(default="qwen3:4b")
    ollama_context_length: int = Field(default=4096, ge=512, le=32768)
    ollama_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)

    # Local storage
    sqlite_path: str = Field(default="./data/john_desktop.db")

    @property
    def data_dir(self) -> Path:
        return Path(self.sqlite_path).resolve().parent


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
