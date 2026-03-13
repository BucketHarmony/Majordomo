"""LLM Gateway — single entry point for all Haiku calls in the bus."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import anthropic

from majordomo_bus.llm_gateway.budget import BudgetTracker
from majordomo_bus.llm_gateway.circuit_breaker import CircuitBreaker, State
from majordomo_bus.llm_gateway.cost_logger import CostLogger, estimate_cost
from majordomo_bus.llm_gateway.rate_limiter import RateLimiter
from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority
from majordomo_bus.models.llm import LLMCallResult

if TYPE_CHECKING:
    from majordomo_bus.store.event_store import EventStore

log = logging.getLogger(__name__)


class LLMGateway:
    def __init__(
        self,
        api_key: str,
        model: str,
        circuit_breaker: CircuitBreaker,
        rate_limiter: RateLimiter,
        budget: BudgetTracker,
        cost_logger: CostLogger,
        event_store: "EventStore | None" = None,
        timeout: float = 30.0,
        dry_run: bool = False,
    ) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key) if api_key else None
        self._model = model
        self.circuit_breaker = circuit_breaker
        self.rate_limiter = rate_limiter
        self.budget = budget
        self.cost_logger = cost_logger
        self._event_store = event_store
        self._timeout = timeout
        self.dry_run = dry_run

    def set_event_store(self, store: "EventStore") -> None:
        self._event_store = store

    async def complete(
        self,
        prompt: str,
        system: str = "",
        max_tokens: int = 500,
        purpose: str = "general",
    ) -> LLMCallResult:
        # 1. Circuit breaker check
        if not self.circuit_breaker.allow_request():
            return LLMCallResult(
                response_text="",
                success=False,
                error=f"Circuit breaker is {self.circuit_breaker.state.value}",
                model=self._model,
            )

        # 2. Budget check
        budget_err = await self.budget.check_budget(max_tokens)
        if budget_err:
            await self._publish_event(
                f"Budget exceeded: {budget_err}",
                {"purpose": purpose, "error": budget_err},
                priority=Priority.NOTABLE,
            )
            return LLMCallResult(
                response_text="",
                success=False,
                error=budget_err,
                model=self._model,
            )

        # 3. Rate limiter
        if not await self.rate_limiter.acquire():
            return LLMCallResult(
                response_text="",
                success=False,
                error="Rate limiter queue full",
                model=self._model,
            )

        # 4. Dry run
        if self.dry_run:
            est_tokens = len(prompt.split()) + len(system.split())
            self.circuit_breaker.record_success(0.0)
            result = LLMCallResult(
                response_text=f"[DRY RUN] Would have called Haiku with ~{est_tokens} tokens",
                prompt_tokens=est_tokens,
                completion_tokens=0,
                cost_dollars=0.0,
                latency_ms=0.0,
                model=self._model,
                success=True,
            )
            await self.cost_logger.log_call(
                purpose=purpose,
                model=self._model,
                prompt_tokens=est_tokens,
                completion_tokens=0,
                cost_dollars=0.0,
                latency_ms=0.0,
                success=True,
            )
            await self._publish_event(
                f"[DRY RUN] Haiku call: {purpose}, ~{est_tokens} tokens",
                {"purpose": purpose, "dry_run": True, "estimated_tokens": est_tokens},
            )
            return result

        # 5. Call Anthropic
        if not self._client:
            self.circuit_breaker.record_failure()
            return LLMCallResult(
                response_text="",
                success=False,
                error="No API key configured",
                model=self._model,
            )

        t0 = time.monotonic()
        try:
            messages = [{"role": "user", "content": prompt}]
            kwargs: dict = {
                "model": self._model,
                "max_tokens": max_tokens,
                "messages": messages,
            }
            if system:
                kwargs["system"] = system

            response = await self._client.messages.create(
                **kwargs,
                timeout=self._timeout,
            )

            latency_s = time.monotonic() - t0
            latency_ms = latency_s * 1000

            pt = response.usage.input_tokens
            ct = response.usage.output_tokens
            cost = estimate_cost(pt, ct, self._model)
            text = response.content[0].text if response.content else ""

            # 6. Record success
            self.circuit_breaker.record_success(latency_s)
            self.circuit_breaker.record_latency(latency_s)

            # 7. Log cost
            await self.cost_logger.log_call(
                purpose=purpose,
                model=self._model,
                prompt_tokens=pt,
                completion_tokens=ct,
                cost_dollars=cost,
                latency_ms=latency_ms,
                success=True,
            )

            # 8. Publish event
            lod_0 = f"Haiku call: {purpose}, {pt} prompt / {ct} completion, ${cost:.4f}"
            await self._publish_event(
                lod_0,
                {
                    "purpose": purpose,
                    "model": self._model,
                    "prompt_tokens": pt,
                    "completion_tokens": ct,
                    "cost_dollars": cost,
                    "latency_ms": latency_ms,
                    "success": True,
                },
                lod_2={
                    "prompt": prompt,
                    "system": system,
                    "response": text,
                    "purpose": purpose,
                },
            )

            return LLMCallResult(
                response_text=text,
                prompt_tokens=pt,
                completion_tokens=ct,
                cost_dollars=cost,
                latency_ms=latency_ms,
                model=self._model,
                success=True,
            )

        except Exception as exc:
            latency_s = time.monotonic() - t0
            latency_ms = latency_s * 1000
            self.circuit_breaker.record_failure()

            await self.cost_logger.log_call(
                purpose=purpose,
                model=self._model,
                prompt_tokens=0,
                completion_tokens=0,
                cost_dollars=0.0,
                latency_ms=latency_ms,
                success=False,
            )

            error_msg = str(exc)
            await self._publish_event(
                f"Haiku call FAILED: {purpose}, {error_msg[:80]}",
                {
                    "purpose": purpose,
                    "error": error_msg,
                    "latency_ms": latency_ms,
                    "success": False,
                },
                priority=Priority.NOTABLE,
            )

            return LLMCallResult(
                response_text="",
                success=False,
                error=error_msg,
                model=self._model,
                latency_ms=latency_ms,
            )

    async def _publish_event(
        self,
        lod_0: str,
        lod_1: dict | None = None,
        lod_2: dict | None = None,
        priority: Priority = Priority.ROUTINE,
    ) -> None:
        if self._event_store is None:
            return
        try:
            await self._event_store.publish(EventCreate(
                source=EventSource.LLM_GATEWAY,
                type=EventType.LLM_CALL,
                priority=priority,
                trigger="llm_gateway",
                lod_0=lod_0,
                lod_1=lod_1,
                lod_2=lod_2,
            ))
        except Exception:
            log.exception("Failed to publish LLM event")
