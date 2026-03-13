"""Tests for LLM Gateway components."""

from __future__ import annotations

import pytest

from majordomo_bus.llm_gateway.circuit_breaker import CircuitBreaker, State
from majordomo_bus.llm_gateway.cost_logger import estimate_cost


def test_circuit_breaker_starts_closed():
    cb = CircuitBreaker(failure_threshold=3)
    assert cb.state == State.CLOSED
    assert cb.allow_request()


def test_circuit_breaker_opens_on_failures():
    cb = CircuitBreaker(failure_threshold=3)
    cb.record_failure()
    assert cb.state == State.CLOSED
    cb.record_failure()
    assert cb.state == State.CLOSED
    cb.record_failure()
    assert cb.state == State.OPEN
    assert not cb.allow_request()


def test_circuit_breaker_half_open():
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.0)
    cb.record_failure()
    cb.record_failure()
    # First check opens it, second check sees timeout expired → HALF_OPEN
    _ = cb.state  # OPEN, sets _opened_at
    import time
    time.sleep(0.01)
    assert cb.state == State.HALF_OPEN
    assert cb.allow_request()


def test_circuit_breaker_closes_on_success():
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.0)
    cb.record_failure()
    cb.record_failure()
    # Goes to HALF_OPEN
    _ = cb.state
    cb.record_success()
    assert cb.state == State.CLOSED


def test_circuit_breaker_reset():
    cb = CircuitBreaker(failure_threshold=2)
    cb.record_failure()
    cb.record_failure()
    assert cb.state == State.OPEN
    cb.reset()
    assert cb.state == State.CLOSED


def test_cost_estimate():
    cost = estimate_cost(1000, 500)
    assert cost > 0
    assert cost == (1000 * 0.80 / 1_000_000) + (500 * 4.00 / 1_000_000)


@pytest.mark.asyncio
async def test_gateway_dry_run(gateway):
    result = await gateway.complete("Hello", purpose="test")
    assert result.success
    assert "[DRY RUN]" in result.response_text


@pytest.mark.asyncio
async def test_gateway_circuit_open(gateway):
    gateway.circuit_breaker.record_failure()
    gateway.circuit_breaker.record_failure()
    gateway.circuit_breaker.record_failure()
    result = await gateway.complete("Hello", purpose="test")
    assert not result.success
    assert "Circuit breaker" in result.error


@pytest.mark.asyncio
async def test_budget_check(budget):
    err = await budget.check_budget(500)
    assert err is None  # should pass

    err = await budget.check_budget(501)
    assert err is not None  # exceeds per-call max


@pytest.mark.asyncio
async def test_rate_limiter(rate_limiter):
    # Should acquire immediately
    assert await rate_limiter.acquire()


@pytest.mark.asyncio
async def test_cost_logger_summary(cost_logger):
    await cost_logger.log_call(
        purpose="test",
        model="haiku",
        prompt_tokens=100,
        completion_tokens=50,
        cost_dollars=0.001,
        latency_ms=200,
        success=True,
    )
    summary = await cost_logger.get_cost_summary("day")
    assert summary["total_calls"] == 1
    assert summary["total_prompt_tokens"] == 100
    assert summary["by_purpose"]["test"]["calls"] == 1
