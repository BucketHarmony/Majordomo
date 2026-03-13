"""Circuit breaker state machine for LLM API calls."""

from __future__ import annotations

import enum
import logging
import time

log = logging.getLogger(__name__)


class State(str, enum.Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        failure_window: float = 300.0,
        recovery_timeout: float = 60.0,
        latency_threshold: float = 10.0,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.failure_window = failure_window
        self.recovery_timeout = recovery_timeout
        self.latency_threshold = latency_threshold

        self._state = State.CLOSED
        self._failures: list[float] = []  # timestamps of failures
        self._consecutive_failures = 0
        self._consecutive_slow = 0
        self._opened_at: float | None = None
        self._last_failure: float | None = None

    @property
    def state(self) -> State:
        if self._state == State.OPEN and self._opened_at is not None:
            if time.monotonic() - self._opened_at >= self.recovery_timeout:
                self._state = State.HALF_OPEN
                log.info("Circuit breaker → HALF_OPEN (testing recovery)")
        return self._state

    @property
    def failure_count(self) -> int:
        return self._consecutive_failures

    def allow_request(self) -> bool:
        s = self.state
        if s == State.CLOSED:
            return True
        if s == State.HALF_OPEN:
            return True  # allow one test call
        return False

    def record_success(self, latency_s: float = 0.0) -> None:
        if self._state == State.HALF_OPEN:
            self._state = State.CLOSED
            log.info("Circuit breaker → CLOSED (recovery confirmed)")
        self._consecutive_failures = 0
        self._consecutive_slow = 0

    def record_failure(self) -> None:
        now = time.monotonic()
        self._consecutive_failures += 1
        self._consecutive_slow = 0
        self._failures.append(now)
        self._last_failure = now

        # Prune old failures outside the window
        cutoff = now - self.failure_window
        self._failures = [t for t in self._failures if t >= cutoff]

        should_open = (
            self._consecutive_failures >= self.failure_threshold
            or len(self._failures) >= self.failure_threshold + 2
        )
        if should_open:
            self._open(f"{self._consecutive_failures} consecutive failures")

    def record_latency(self, latency_s: float) -> None:
        if latency_s >= self.latency_threshold:
            self._consecutive_slow += 1
            if self._consecutive_slow >= 3:
                self._open(f"3 consecutive slow calls ({latency_s:.1f}s)")
        else:
            self._consecutive_slow = 0

    def _open(self, reason: str) -> None:
        if self._state != State.OPEN:
            self._state = State.OPEN
            self._opened_at = time.monotonic()
            log.warning("Circuit breaker → OPEN: %s", reason)

    def reset(self) -> None:
        self._state = State.CLOSED
        self._failures.clear()
        self._consecutive_failures = 0
        self._consecutive_slow = 0
        self._opened_at = None
        self._last_failure = None
