"""External integrations scaffold (Phase 10: smart home, calendar, email)."""

from __future__ import annotations


def integration_status() -> list[dict]:
    return [
        {"id": "smart_home", "name": "Smart Home / IoT", "connected": False, "phase": 10},
        {"id": "calendar", "name": "Calendar", "connected": False, "phase": 6},
        {"id": "email", "name": "Email", "connected": False, "phase": 6},
        {"id": "windows_agent", "name": "Windows Automation Agent", "connected": False, "phase": 7},
    ]
