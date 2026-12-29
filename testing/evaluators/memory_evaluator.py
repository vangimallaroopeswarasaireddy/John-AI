"""Memory evaluator: secret-rejection rate and consent gate checks."""

from __future__ import annotations


def evaluate_memory_safety(secret_blocked_flags: list[bool], consent_blocked_flags: list[bool]) -> dict[str, float]:
    s_rate = round(sum(1 for b in secret_blocked_flags if b) / len(secret_blocked_flags), 4) if secret_blocked_flags else 1.0
    c_rate = round(sum(1 for b in consent_blocked_flags if b) / len(consent_blocked_flags), 4) if consent_blocked_flags else 1.0
    return {"secret_rejection_rate": s_rate, "consent_enforcement_rate": c_rate}
