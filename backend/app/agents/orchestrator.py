"""Central 12-Agent Coordinator with cycle detection, dedup, timeouts, and DB audit trails."""

from __future__ import annotations

import asyncio
import hashlib
import time
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.agents.base import AgentContext, AgentOutput, BaseAgent
from app.agents.specialists import (
    AutomationAgent,
    CodingAgent,
    DataAnalysisAgent,
    LanguageAgent,
    MasterAgent,
    MemoryAgent,
    PlanningAgent,
    ResearchAgent,
    SecurityAgent,
    VerificationAgent,
    VisionAgent,
    VoiceAgent,
)
from app.database.models import AgentRun

MAX_DELEGATION_DEPTH = 4
_DEDUP_WINDOW_SECONDS = 1.5


class AgentCoordinator:
    def __init__(self) -> None:
        agents: list[BaseAgent] = [
            MasterAgent(),
            ResearchAgent(),
            CodingAgent(),
            LanguageAgent(),
            MemoryAgent(),
            VoiceAgent(),
            VisionAgent(),
            PlanningAgent(),
            VerificationAgent(),
            DataAnalysisAgent(),
            SecurityAgent(),
            AutomationAgent(),
        ]
        self._agents: dict[str, BaseAgent] = {a.name: a for a in agents}
        self._recent_keys: dict[str, float] = {}

    def list_agents(self) -> list[dict[str, Any]]:
        return [a.descriptor() for a in self._agents.values()]

    def get_agent(self, name: str) -> BaseAgent | None:
        return self._agents.get(name.strip().lower())

    def _record_run(
        self,
        db: Session,
        *,
        run_id: str,
        user_id: int,
        agent_name: str,
        chain: tuple[str, ...],
        output: AgentOutput,
        duration_ms: int,
    ) -> None:
        db.add(
            AgentRun(
                run_id=run_id,
                user_id=user_id,
                agent_name=agent_name,
                status=output.status,
                summary=output.summary[:400],
                delegation_chain=" -> ".join(chain)[:240],
                duration_ms=duration_ms,
                error=output.error[:1000],
            )
        )
        db.commit()

    async def run_agent(
        self,
        name: str,
        context: AgentContext,
        *,
        _parent_chain: tuple[str, ...] = (),
        allow_duplicate: bool = True,
    ) -> tuple[AgentOutput, str]:
        agent = self.get_agent(name)
        if agent is None:
            raise KeyError(f"Unknown agent '{name}'.")

        run_id = uuid.uuid4().hex[:16]
        chain = _parent_chain + (agent.name,)

        # Circular delegation protection
        if agent.name in _parent_chain:
            out = AgentOutput(
                agent_name=agent.name,
                status="blocked",
                summary=f"Circular delegation blocked: {' -> '.join(chain)}",
                error="circular_delegation",
            )
            self._record_run(
                context.db,
                run_id=run_id,
                user_id=context.user_id,
                agent_name=agent.name,
                chain=chain,
                output=out,
                duration_ms=0,
            )
            return out, run_id

        # Max depth guard
        if len(chain) > MAX_DELEGATION_DEPTH:
            out = AgentOutput(
                agent_name=agent.name,
                status="blocked",
                summary=f"Max delegation depth ({MAX_DELEGATION_DEPTH}) exceeded.",
                error="max_depth_exceeded",
            )
            self._record_run(
                context.db,
                run_id=run_id,
                user_id=context.user_id,
                agent_name=agent.name,
                chain=chain,
                output=out,
                duration_ms=0,
            )
            return out, run_id

        # Short-window duplicate execution guard when requested by top-level API
        if not allow_duplicate:
            now = time.monotonic()
            msg_hash = hashlib.sha256(context.message.encode("utf-8")).hexdigest()[:16]
            dedup_key = f"{context.user_id}:{agent.name}:{msg_hash}"
            last_ts = self._recent_keys.get(dedup_key)
            if last_ts is not None and (now - last_ts) < _DEDUP_WINDOW_SECONDS:
                out = AgentOutput(
                    agent_name=agent.name,
                    status="blocked",
                    summary="Duplicate task request prevented within cooldown window.",
                    error="duplicate_task",
                )
                self._record_run(
                    context.db,
                    run_id=run_id,
                    user_id=context.user_id,
                    agent_name=agent.name,
                    chain=chain,
                    output=out,
                    duration_ms=0,
                )
                return out, run_id
            self._recent_keys[dedup_key] = now
            # Bound cache size
            if len(self._recent_keys) > 512:
                cutoff = now - _DEDUP_WINDOW_SECONDS
                self._recent_keys = {k: v for k, v in self._recent_keys.items() if v >= cutoff}

        child_context = AgentContext(
            user_id=context.user_id,
            message=context.message,
            db=context.db,
            metadata=context.metadata,
            delegation_chain=chain,
            depth=len(chain),
        )

        started = time.perf_counter()
        try:
            out = await asyncio.wait_for(
                agent.run(child_context),
                timeout=agent.timeout_seconds,
            )
        except asyncio.TimeoutError:
            out = AgentOutput(
                agent_name=agent.name,
                status="timeout",
                summary=f"Agent '{agent.name}' exceeded timeout ({agent.timeout_seconds}s).",
                error="timeout",
            )
        except Exception as exc:
            out = AgentOutput(
                agent_name=agent.name,
                status="error",
                summary=f"Agent '{agent.name}' encountered an error.",
                error=str(exc),
            )
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        self._record_run(
            context.db,
            run_id=run_id,
            user_id=context.user_id,
            agent_name=agent.name,
            chain=chain,
            output=out,
            duration_ms=elapsed_ms,
        )
        return out, run_id

    def list_runs(
        self,
        db: Session,
        *,
        user_id: int,
        limit: int = 30,
        agent_name: str | None = None,
    ) -> list[dict[str, Any]]:
        query = db.query(AgentRun).filter(AgentRun.user_id == user_id)
        if agent_name:
            query = query.filter(AgentRun.agent_name == agent_name.strip().lower())
        rows = query.order_by(AgentRun.id.desc()).limit(max(1, min(limit, 100))).all()
        return [
            {
                "run_id": r.run_id,
                "agent_name": r.agent_name,
                "status": r.status,
                "summary": r.summary,
                "delegation_chain": r.delegation_chain,
                "duration_ms": r.duration_ms,
                "error": r.error,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]

    def metrics(self, db: Session, *, user_id: int) -> list[dict[str, Any]]:
        runs = db.query(AgentRun).filter(AgentRun.user_id == user_id).order_by(AgentRun.id.desc()).limit(250).all()
        buckets: dict[str, dict[str, Any]] = {}
        for r in runs:
            b = buckets.setdefault(
                r.agent_name,
                {"agent_name": r.agent_name, "total_runs": 0, "ok_runs": 0, "blocked_runs": 0, "error_runs": 0},
            )
            b["total_runs"] += 1
            if r.status == "ok":
                b["ok_runs"] += 1
            elif r.status == "blocked":
                b["blocked_runs"] += 1
            else:
                b["error_runs"] += 1
        return list(buckets.values())


agent_coordinator = AgentCoordinator()
