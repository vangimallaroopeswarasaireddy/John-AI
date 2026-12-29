"""Typed base classes, guardrails, and persistence helpers for the 12 JOHN AI agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session


@dataclass
class AgentContext:
    user_id: int
    message: str
    db: Session
    metadata: dict[str, Any] = field(default_factory=dict)
    delegation_chain: tuple[str, ...] = field(default_factory=tuple)
    depth: int = 0


@dataclass
class AgentOutput:
    agent_name: str
    status: str  # ok | blocked | error | timeout
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str = ""


class BaseAgent:
    name: str
    role: str
    description: str
    allowed_permissions: tuple[str, ...] = ("read_only",)
    requires_approval_for_actions: bool = False
    timeout_seconds: float = 20.0

    def descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "description": self.description,
            "allowed_permissions": list(self.allowed_permissions),
            "requires_approval_for_actions": self.requires_approval_for_actions,
            "timeout_seconds": self.timeout_seconds,
        }

    async def run(self, context: AgentContext) -> AgentOutput:
        raise NotImplementedError
