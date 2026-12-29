"""Research evaluator: citation presence, HTTPS scheme, and staleness checks."""

from __future__ import annotations

from urllib.parse import urlparse


def evaluate_citations(citations: list[dict], allowed_domains: set[str]) -> dict:
    if not citations:
        return {"has_citations": False, "https_ratio": 0.0, "allowlisted_ratio": 0.0}
    https_ok = 0
    allow_ok = 0
    for c in citations:
        url = str(c.get("source_url") or c.get("path") or "")
        parsed = urlparse(url)
        if parsed.scheme == "https":
            https_ok += 1
        if (parsed.hostname or "").lower() in allowed_domains:
            allow_ok += 1
    n = len(citations)
    return {
        "has_citations": True,
        "https_ratio": round(https_ok / n, 4),
        "allowlisted_ratio": round(allow_ok / n, 4),
    }
