"""GET /health endpoint."""

from __future__ import annotations

import os
import time

from fastapi import APIRouter, Depends

from majordomo_bus.deps import get_event_store, get_gateway
from majordomo_bus.models.health import HealthResponse
from majordomo_bus.store.event_store import EventStore
from majordomo_bus.llm_gateway.gateway import LLMGateway

router = APIRouter()

_start_time = time.monotonic()


@router.get("/health", response_model=HealthResponse)
async def health(
    store: EventStore = Depends(get_event_store),
    gateway: LLMGateway = Depends(get_gateway),
) -> HealthResponse:
    count = await store.get_event_count()
    last_ts = await store.get_last_event_timestamp()

    db_size = 0
    db_path = getattr(store._db, "_connector", None)
    # Try to get DB file size
    if hasattr(store._db, '_conn') and store._db._conn:
        try:
            rows = await store._db.execute_fetchall("PRAGMA database_list")
            for row in rows:
                path = row[2] if len(row) > 2 else None
                if path and os.path.exists(path):
                    db_size = os.path.getsize(path)
                    break
        except Exception:
            pass

    return HealthResponse(
        status="ok",
        uptime_seconds=round(time.monotonic() - _start_time, 1),
        event_count=count,
        last_event_timestamp=last_ts,
        watcher_enabled=True,
        circuit_breaker_state=gateway.circuit_breaker.state.value,
        db_size_bytes=db_size,
    )
