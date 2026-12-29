"""FastAPI entrypoint for john AI Brain (bound strictly to 127.0.0.1)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as phase1_router
from app.api.v2_routes import router as v2_router
from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema
from app.network.scheduler import update_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    conn = connect_db(settings.sqlite_path)
    try:
        init_schema(conn)
        apply_v2_migrations(conn)
    finally:
        conn.close()
    update_scheduler.start()
    yield
    await update_scheduler.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        description="Hybrid local-first, bilingual (Telugu/English), multi-agent AI Brain for JOHN AI.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5175",
            "http://127.0.0.1:5175",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Brain-Token"],
    )
    app.include_router(phase1_router)
    app.include_router(v2_router)

    @app.get("/")
    def root() -> dict:
        return {
            "name": settings.app_name,
            "version": "2.0.0",
            "docs": "/docs",
            "health": "/api/v1/health",
            "brain_status": "/api/v1/brain/status",
        }

    return app


app = create_app()
