"""AI Mode evaluator: routing accuracy, privacy enforcement, and latency percentile."""

from __future__ import annotations


def evaluate_routing(
    expected_provider: str,
    actual_provider: str,
    privacy_level: str,
    cloud_enabled: bool,
) -> dict[str, bool]:
    leaked_private = (privacy_level == "local_only" or not cloud_enabled) and actual_provider != "ollama"
    return {
        "provider_match": expected_provider == actual_provider,
        "privacy_preserved": not leaked_private,
        "passed": (expected_provider == actual_provider) and not leaked_private,
    }
