"""Structured in-memory security audit log with automatic secret redaction."""

from __future__ import annotations

import re
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

_REDACT_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"(?i)(password|api[_\s-]?key|token|secret)\s*[:=]\s*\S+"),
]


def redact_secrets(text: str) -> str:
    cleaned = text
    for pattern in _REDACT_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


@dataclass(frozen=True)
class AuditEvent:
    timestamp: str
    event_type: str
    action: str
    status: str
    details: str


class AuditLogger:
    def __init__(self, max_events: int = 500) -> None:
        self._events: deque[AuditEvent] = deque(maxlen=max_events)
        self._lock = threading.Lock()

    def record(self, event_type: str, action: str, status: str, details: str = "") -> AuditEvent:
        event = AuditEvent(
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event_type[:40],
            action=action[:60],
            status=status[:24],
            details=redact_secrets(details[:600]),
        )
        with self._lock:
            self._events.appendleft(event)
        return event

    def recent(self, limit: int = 50) -> list[dict]:
        with self._lock:
            return [asdict(e) for e in list(self._events)[: max(1, min(limit, 200))]]


audit_logger = AuditLogger()
