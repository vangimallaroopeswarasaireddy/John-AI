"""Environment-based configuration for john AI Brain."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="john AI Brain")
    app_env: str = Field(default="development")
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8200)

    # Privacy & security defaults
    read_only_mode: bool = Field(default=True)
    cloud_enabled: bool = Field(default=False)
    internet_updates_enabled: bool = Field(default=False)
    default_language: str = Field(default="en")  # en | te | te-en
    brain_api_token: str = Field(default="")

    # Local Ollama model candidates
    ollama_url: str = Field(default="http://127.0.0.1:11434")
    reasoning_model: str = Field(default="qwen3.5:4b")
    alt_reasoning_model: str = Field(default="qwen3:4b")
    vision_model: str = Field(default="gemma3:4b")
    embed_model: str = Field(default="nomic-embed-text")
    ollama_context_length: int = Field(default=4096, ge=512, le=32768)

    # Optional cloud providers (strictly inactive unless CLOUD_ENABLED=true)
    cloud_provider: str = Field(default="gemini")  # gemini | openai | openrouter
    cloud_gemini_model: str = Field(default="gemini-2.5-flash")
    cloud_openai_model: str = Field(default="gpt-4o-mini")
    cloud_openrouter_model: str = Field(default="openai/gpt-4o-mini")
    gemini_api_key: str = Field(default="")
    openai_api_key: str = Field(default="")
    openrouter_api_key: str = Field(default="")

    # SQLite storage
    sqlite_path: str = Field(default="./data/john_brain.db")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
