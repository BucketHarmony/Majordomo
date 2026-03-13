"""Routes for memory search (Qdrant vector store)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request

from majordomo_bus.memory_curator.memory_writer import MemoryWriter

router = APIRouter(prefix="/memory", tags=["memory"])


def _get_writer(request: Request) -> Optional[MemoryWriter]:
    return getattr(request.app.state, "memory_writer", None)


@router.get("/search")
async def search_memories(
    request: Request,
    q: str = Query(..., description="Search query text"),
    limit: int = Query(5, ge=1, le=20),
    threshold: float = Query(0.0, ge=0.0, le=1.0),
) -> list[dict[str, Any]]:
    writer = _get_writer(request)
    if writer is None:
        return []
    return await writer.search(q, limit=limit, score_threshold=threshold)


@router.get("/status")
async def memory_status(request: Request) -> dict[str, Any]:
    writer = _get_writer(request)
    if writer is None:
        return {"available": False, "reason": "Memory writer not configured"}
    return {"available": writer._ready, "collection": writer._collection}
