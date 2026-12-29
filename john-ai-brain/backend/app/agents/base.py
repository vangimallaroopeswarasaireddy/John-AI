"""Base contract and SQLite run logging for specialized JOHN AI agents."""

from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.database.migrations import apply_v2_migrations
from app.database.sqlite import connect_db, init_schema


@dataclass(frozen=True)
class AgentContext:
    message: str
    language: str = "en"
    privacy_level: str = "local_only"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentOutput:
    agent_name: str
    status: str  # ok | blocked | error
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    latency_ms: int = 0
    error: str | None = None


def record_agent_run(output: AgentOutput, task_summary: str) -> str:
    """Persist every REAL agent execution to SQLite agent_runs (never logs fake runs)."""
    run_id = uuid.uuid4().hex[:16]
    now = datetime.now(timezone.utc).isoformat()
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        apply_v2_migrations(conn)
        conn.execute(
            """
            INSERT INTO agent_runs (id, agent_name, task_summary, status, latency_ms, result_summary, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                output.agent_name,
                task_summary[:240],
                output.status,
                output.latency_ms,
                output.summary[:400],
                output.error[:300] if output.error else None,
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return run_id


def list_agent_runs(limit: int = 50, agent_name: str | None = None) -> list[dict[str, Any]]:
    conn = connect_db(get_settings().sqlite_path)
    try:
        init_schema(conn)
        apply_v2_migrations(conn)
        if agent_name:
            rows = conn.execute(
                "SELECT * FROM agent_runs WHERE agent_name = ? ORDER BY created_at DESC LIMIT ?",
                (agent_name, max(1, min(limit, 200))),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


class BaseAgent(ABC):
    name: str
    role: str
    description: str
    requires_approval_for_actions: bool = False

    def descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "description": self.description,
            "requires_approval_for_actions": self.requires_approval_for_actions,
        }

    @abstractmethod
    async def run(self, context: AgentContext) -> AgentOutput:
        raise NotImplementedError

    async def execute_and_log(self, context: AgentContext) -> tuple[AgentOutput, str]:
        started = time.perf_counter()
        try:
            out = await self.run(context)
            elapsed = int((time.perf_counter() - started) * 1000)
            if out.latency_ms == 0:
                out = AgentOutput(
                    agent_name=out.agent_name,
                    status=out.status,
                    summary=out.summary,
                    data=out.data,
                    latency_ms=elapsed,
                    error=out.error,
                )
        except Exception as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            out = AgentOutput(
                agent_name=self.name,
                status="error",
                summary=f"{self.name} failed.",
                latency_ms=elapsed,
                error=str(exc),
            )
        run_id = record_agent_run(out, context.message)
        return out, run_id
