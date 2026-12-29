"""Local session token guard (localhost binding alone is not sufficient security)."""

from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, status

from app.config import get_settings


def verify_local_session(
    x_brain_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    expected = get_settings().brain_api_token.strip()
    if not expected:
        return  # Token optional in unconfigured local dev mode

    provided = x_brain_token or ""
    if not provided and authorization and authorization.startswith("Bearer "):
        provided = authorization.removeprefix("Bearer ").strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing local session token.",
        )
