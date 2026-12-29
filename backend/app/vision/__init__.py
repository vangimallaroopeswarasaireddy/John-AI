"""Computer vision and document analysis module (Milestone D)."""

from __future__ import annotations

from app.vision.analyzer import vision_capabilities


def vision_status() -> dict:
    return vision_capabilities()
