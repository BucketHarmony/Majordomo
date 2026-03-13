"""LLM Gateway routes — /llm/*."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from majordomo_bus.deps import get_cost_logger, get_gateway
from majordomo_bus.llm_gateway.cost_logger import CostLogger
from majordomo_bus.llm_gateway.gateway import LLMGateway
from majordomo_bus.models.llm import BudgetConfig, CircuitBreakerState, LLMConfig

router = APIRouter(prefix="/llm")


@router.get("/costs")
async def get_costs(
    period: str = Query("day", pattern="^(hour|day|week)$"),
    cost_logger: CostLogger = Depends(get_cost_logger),
) -> dict[str, Any]:
    return await cost_logger.get_cost_summary(period)


@router.get("/budget", response_model=BudgetConfig)
async def get_budget(
    gateway: LLMGateway = Depends(get_gateway),
) -> BudgetConfig:
    b = gateway.budget
    return BudgetConfig(
        max_tokens_per_call=b.max_tokens_per_call,
        max_tokens_per_hour=b.max_tokens_per_hour,
        max_tokens_per_day=b.max_tokens_per_day,
        max_cost_per_day=b.max_cost_per_day,
    )


@router.put("/budget", response_model=BudgetConfig)
async def update_budget(
    body: BudgetConfig,
    gateway: LLMGateway = Depends(get_gateway),
) -> BudgetConfig:
    gateway.budget.max_tokens_per_call = body.max_tokens_per_call
    gateway.budget.max_tokens_per_hour = body.max_tokens_per_hour
    gateway.budget.max_tokens_per_day = body.max_tokens_per_day
    gateway.budget.max_cost_per_day = body.max_cost_per_day
    return body


@router.get("/config", response_model=LLMConfig)
async def get_llm_config(
    gateway: LLMGateway = Depends(get_gateway),
) -> LLMConfig:
    return LLMConfig(
        model=gateway._model,
        dry_run=gateway.dry_run,
        rate_limit_per_minute=gateway.rate_limiter.max_per_minute,
        queue_max_depth=gateway.rate_limiter.queue_max_depth,
        timeout_seconds=int(gateway._timeout),
    )


@router.put("/config", response_model=LLMConfig)
async def update_llm_config(
    body: LLMConfig,
    gateway: LLMGateway = Depends(get_gateway),
) -> LLMConfig:
    gateway.dry_run = body.dry_run
    gateway.rate_limiter.max_per_minute = body.rate_limit_per_minute
    gateway.rate_limiter.queue_max_depth = body.queue_max_depth
    gateway._timeout = float(body.timeout_seconds)
    return body


@router.get("/circuit-breaker", response_model=CircuitBreakerState)
async def get_circuit_breaker(
    gateway: LLMGateway = Depends(get_gateway),
) -> CircuitBreakerState:
    cb = gateway.circuit_breaker
    return CircuitBreakerState(
        state=cb.state.value,
        failure_count=cb.failure_count,
    )
