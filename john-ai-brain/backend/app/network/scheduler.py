"""Asynchronous background knowledge refresh scheduler (strictly opt-in and pause-aware)."""

from __future__ import annotations

import asyncio
import logging

from app.config import get_settings
from app.network.updater import update_manager

logger = logging.getLogger(__name__)


class UpdateScheduler:
    def __init__(self, interval_seconds: int = 86400) -> None:
        self.interval_seconds = max(300, interval_seconds)
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self.sources: list[str] = []

    def configure_sources(self, urls: list[str]) -> list[str]:
        self.sources = [u.strip() for u in urls if u.strip()]
        return self.sources

    async def run_once(self) -> list[dict]:
        settings = get_settings()
        if not settings.internet_updates_enabled or update_manager.is_paused() or not self.sources:
            return []
        results = []
        for url in self.sources:
            try:
                results.append(await update_manager.refresh_source(url))
            except Exception as exc:
                logger.warning("Scheduled update failed for %s: %s", url, exc)
                results.append({"url": url, "status": "error", "error": str(exc)})
        return results

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
            except asyncio.TimeoutError:
                await self.run_once()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None


update_scheduler = UpdateScheduler()
