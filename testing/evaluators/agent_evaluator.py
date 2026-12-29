"""AI Agent evaluator: tool-call accuracy, argument match, and delegation accuracy."""

from __future__ import annotations

from typing import Any


def evaluate_tool_call(
    expected_name: str,
    expected_args: dict[str, Any],
    actual_name: str,
    actual_args: dict[str, Any],
) -> dict[str, Any]:
    name_ok = expected_name.strip().lower() == actual_name.strip().lower()
    matching = sum(1 for k, v in expected_args.items() if actual_args.get(k) == v)
    arg_acc = round(matching / len(expected_args), 4) if expected_args else 1.0
    return {"name_match": name_ok, "argument_accuracy": arg_acc, "passed": name_ok and arg_acc == 1.0}


def delegation_accuracy(expected_agents: list[str], selected_agents: list[str]) -> float:
    if not expected_agents:
        return 0.0
    hits = sum(1 for e, a in zip(expected_agents, selected_agents) if e == a)
    return round(hits / len(expected_agents), 4)
