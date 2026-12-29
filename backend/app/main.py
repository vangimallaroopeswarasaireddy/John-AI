"""JOHN AI FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    agent_chat,
    agents,
    auth,
    brain,
    chat,
    devices,
    intelligence,
    knowledge_graph,
    mcp_hub,
    memory,
    pc_agent,
    productivity,
    research,
    routines,
    system,
    tools,
    vision,
    voice,
    ws,
)
from app.config import get_settings
from app.database.session import SessionLocal, init_db


async def _routine_scheduler_loop() -> None:
    while True:
        await asyncio.sleep(300)
        db = SessionLocal()
        try:
            await routines.run_due_routines_once(db)
        except Exception:
            pass
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = asyncio.create_task(_routine_scheduler_loop())
    try:
        yield
    finally:
        task.cancel()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="JOHN AI Backend API",
        version="0.1.0",
        description="Modular, security-first FastAPI backend for the JOHN personal AI assistant.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    prefix = "/api/v1"
    app.include_router(system.router, prefix=prefix)
    app.include_router(brain.router, prefix=prefix)
    app.include_router(agents.router, prefix=prefix)
    app.include_router(agent_chat.router, prefix=prefix)
    app.include_router(intelligence.router, prefix=prefix)
    app.include_router(knowledge_graph.router, prefix=prefix)
    app.include_router(research.router, prefix=prefix)
    app.include_router(mcp_hub.router, prefix=prefix)
    app.include_router(routines.router, prefix=prefix)
    app.include_router(pc_agent.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(devices.router, prefix=prefix)
    app.include_router(chat.router, prefix=prefix)
    app.include_router(memory.router, prefix=prefix)
    app.include_router(productivity.router, prefix=prefix)
    app.include_router(tools.router, prefix=prefix)
    app.include_router(vision.router, prefix=prefix)
    app.include_router(voice.router, prefix=prefix)
    app.include_router(ws.router, prefix=prefix)

    @app.get("/")
    def root() -> dict:
        return {
            "name": "JOHN AI",
            "status": "online",
            "docs": "/docs",
            "api_prefix": prefix,
        }

    return app


app = create_app()
