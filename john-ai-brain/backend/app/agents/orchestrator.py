"""Central coordinator for the 11 specialized JOHN AI Brain 2.0 agents."""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentOutput, BaseAgent, list_agent_runs
from app.agents.specialists import (
    AutomationAgent,
    CodingAgent,
    LanguageAgent,
    LearningAgent,
    MemoryAgent,
    PlanningAgent,
    ResearchAgent,
    SecurityAgent,
    VerificationAgent,
    VisionAgent,
    VoiceAgent,
)


class AgentOrchestrator:
    def __init__(self) -> None:
        agents: list[BaseAgent] = [
            ResearchAgent(),
            CodingAgent(),
            LanguageAgent(),
            LearningAgent(),
            MemoryAgent(),
            VerificationAgent(),
            VoiceAgent(),
            VisionAgent(),
            PlanningAgent(),
            SecurityAgent(),
            AutomationAgent(),
        ]
        self._agents: dict[str, BaseAgent] = {a.name: a for a in agents}

    def list_agents(self) -> list[dict[str, Any]]:
        return [a.descriptor() for a in self._agents.values()]

    def get_agent(self, name: str) -> BaseAgent | None:
        return self._agents.get(name.strip().lower())

    async def run_agent(self, name: str, context: AgentContext) -> tuple[AgentOutput, str]:
        agent = self.get_agent(name)
        if agent is None:
            raise KeyError(f"Unknown agent: '{name}'.")
        return await agent.execute_and_log(context)

    def recent_runs(self, limit: int = 50, agent_name: str | None = None) -> list[dict[str, Any]]:
        return list_agent_runs(limit=limit, agent_name=agent_name)

    def agent_metrics(self) -> list[dict[str, Any]]:
        runs = list_agent_runs(limit=200)
        stats: dict[str, dict[str, Any]] = {}
        for r in runs:
            name = r["agent_name"]
            bucket = stats.setdefault(name, {"agent_name": name, "total_runs": 0, "ok_runs": 0, "blocked_runs": 0, "error_runs": 0})
            bucket["total_runs"] += 1
            if r["status"] == "ok":
                bucket["ok_runs"] += 1
            elif r["status"] == "blocked":
                bucket["blocked_runs"] += 1
            else:
                bucket["error_runs"] += 1
        return list(stats.values())


agent_orchestrator = AgentOrchestrator()
