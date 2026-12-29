"""Canonical Pydantic v2 schema for every JOHN AI test case and run report."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low"]
ExecStatus = Literal["generated", "passed", "failed", "skipped", "blocked"]

CATEGORY_ALLOCATION: dict[str, int] = {
    "ai_brain": 12_000,
    "ai_agents": 12_000,
    "ai_modes": 6_000,
    "language": 12_000,
    "research": 8_000,
    "memory": 6_000,
    "voice": 8_000,
    "vision": 5_000,
    "automation": 5_000,
    "android": 4_000,
    "api": 5_000,  # API and Database combined allocation
    "security": 6_000,
    "performance": 4_000,
    "integrations": 3_000,
    "regression": 4_000,
}


class TestCaseRecord(BaseModel):
    test_id: str = Field(min_length=5, max_length=64)
    category: str
    subcategory: str
    description: str
    input_data: dict[str, Any]
    preconditions: str = "isolated_test_env"
    expected_result: str
    actual_result: str | None = None
    evaluation_method: str
    dataset_ref: str | None = None
    severity: Severity = "medium"
    status: ExecStatus = "generated"
    timestamp: str | None = None
    duration_ms: float | None = None
    logs: str | None = None
    evidence: str | None = None
    software_version: str = "john-ai-brain-2.0.0"
