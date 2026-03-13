"""Token-bucket rate limiter with async queue for LLM calls."""

from __future__ import annotations

import asyncio
import logging
import time

log = logging.getLogger(__name__)


class RateLimiter:
    def __init__(
        self,
        max_per_minute: int = 5,
        queue_max_depth: int = 20,
    ) -> None:
        self.max_per_minute = max_per_minute
        self.queue_max_depth = queue_max_depth
        self._tokens: float = float(max_per_minute)
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()
        self._queue_size = 0

    async def acquire(self) -> bool:
        """Acquire a token. Returns True if acquired, False if queue is full."""
        async with self._lock:
            self._refill()
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return True

            # Need to queue
            if self._queue_size >= self.queue_max_depth:
                log.warning("Rate limiter queue full (%d), dropping call", self._queue_size)
                return False
            self._queue_size += 1

        # Wait for a token outside the lock
        try:
            while True:
                await asyncio.sleep(0.5)
                async with self._lock:
                    self._refill()
                    if self._tokens >= 1.0:
                        self._tokens -= 1.0
                        self._queue_size -= 1
                        return True
        except asyncio.CancelledError:
            async with self._lock:
                self._queue_size -= 1
            raise

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        # Refill rate: max_per_minute tokens per 60 seconds
        new_tokens = elapsed * (self.max_per_minute / 60.0)
        self._tokens = min(float(self.max_per_minute), self._tokens + new_tokens)
        self._last_refill = now
