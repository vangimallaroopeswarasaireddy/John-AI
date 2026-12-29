"""Simple sliding-window in-memory rate limiter for API protection."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait before retrying.",
                )
            dq.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def limit_auth(request: Request) -> None:
    settings = get_settings()
    client = request.client.host if request.client else "unknown"
    rate_limiter.check(f"auth:{client}", settings.auth_rate_limit_per_minute)


def limit_api(request: Request) -> None:
    settings = get_settings()
    client = request.client.host if request.client else "unknown"
    rate_limiter.check(f"api:{client}", settings.rate_limit_requests_per_minute)
