"""Shared test fixtures."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import aiosqlite
import pytest
import pytest_asyncio

from majordomo_bus.config import Settings
from majordomo_bus.db.config_store import ConfigStore
from majordomo_bus.db.database import connect
from majordomo_bus.llm_gateway.budget import BudgetTracker
from majordomo_bus.llm_gateway.circuit_breaker import CircuitBreaker
from majordomo_bus.llm_gateway.cost_logger import CostLogger
from majordomo_bus.llm_gateway.gateway import LLMGateway
from majordomo_bus.llm_gateway.rate_limiter import RateLimiter
from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority
from majordomo_bus.scheduling.task_store import TaskStore
from majordomo_bus.store.chat_store import ChatStore
from majordomo_bus.db.agent_registry import AgentRegistry
from majordomo_bus.store.event_store import EventStore


@pytest_asyncio.fixture
async def db():
    """In-memory SQLite database with schema applied."""
    conn = await connect(":memory:")
    yield conn
    await conn.close()


@pytest_asyncio.fixture
async def event_store(db):
    return EventStore(db)


@pytest_asyncio.fixture
async def agent_registry(db):
    return AgentRegistry(db)


@pytest_asyncio.fixture
async def chat_store(db):
    return ChatStore(db)


@pytest_asyncio.fixture
async def config_store(db):
    return ConfigStore(db)


@pytest_asyncio.fixture
async def task_store(db):
    return TaskStore(db)


@pytest_asyncio.fixture
async def cost_logger(db):
    return CostLogger(db)


@pytest_asyncio.fixture
async def circuit_breaker():
    return CircuitBreaker(failure_threshold=3, recovery_timeout=1.0)


@pytest_asyncio.fixture
async def rate_limiter():
    return RateLimiter(max_per_minute=60, queue_max_depth=5)


@pytest_asyncio.fixture
async def budget(db):
    return BudgetTracker(db, max_tokens_per_call=500, max_tokens_per_hour=50000, max_tokens_per_day=500000, max_cost_per_day=5.0)


@pytest_asyncio.fixture
async def gateway(db, event_store, circuit_breaker, rate_limiter, budget, cost_logger):
    gw = LLMGateway(
        api_key="",
        model="test-model",
        circuit_breaker=circuit_breaker,
        rate_limiter=rate_limiter,
        budget=budget,
        cost_logger=cost_logger,
        event_store=event_store,
        timeout=5.0,
        dry_run=True,
    )
    return gw


@pytest_asyncio.fixture
async def test_settings():
    return Settings(
        db_path=":memory:",
        anthropic_api_key="test-key",
        llm_dry_run=True,
        heartbeat_enabled=False,
    )
