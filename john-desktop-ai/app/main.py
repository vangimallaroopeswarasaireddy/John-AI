"""FastAPI entrypoint for john Desktop AI (bound strictly to 127.0.0.1)."""

from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import router as phase1_router
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Local-first Windows computer-use AI assistant powered by FastAPI and Ollama.",
    )
    app.include_router(phase1_router)

    @app.get("/")
    def root() -> dict:
        return {
            "name": settings.app_name,
            "version": "0.1.0",
            "docs": "/docs",
            "health": "/api/v1/health",
            "read_only_mode": settings.read_only_mode,
        }

    return app


app = create_app()
