"""External tool routes — /tools/* endpoints for agent capabilities."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from astral import LocationInfo
from astral.sun import sun
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator

from majordomo_bus.config import Settings
from majordomo_bus.deps import get_discord, get_memory_writer, get_settings
from majordomo_bus.memory_curator.memory_writer import MemoryWriter
from majordomo_bus.notifications.discord import DiscordNotifier

log = logging.getLogger(__name__)

router = APIRouter(prefix="/tools")


# --------------- /tools/search ---------------

@router.get("/search")
async def web_search(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    max_results: int = Query(5, ge=1, le=20, description="Max results to return"),
) -> dict[str, Any]:
    """Search the web using DuckDuckGo. Returns text snippets and URLs."""
    from ddgs import DDGS

    try:
        with DDGS() as ddgs:
            raw = list(ddgs.text(q, max_results=max_results))

        results = [
            {
                "title": r.get("title", ""),
                "snippet": r.get("body", ""),
                "url": r.get("href", ""),
            }
            for r in raw
        ]
        return {"query": q, "results": results, "count": len(results)}

    except Exception as e:
        log.warning("Web search failed for %r: %s", q, e)
        return {"query": q, "results": [], "count": 0, "error": str(e)}


# --------------- /tools/time ---------------

@router.get("/time")
async def get_time(
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Return current time, date, day-of-week, sunrise/sunset, and daylight flag."""
    tz = ZoneInfo(settings.location_timezone)
    now_utc = datetime.now(ZoneInfo("UTC"))
    now_local = now_utc.astimezone(tz)

    # Sunrise / sunset via astral
    loc = LocationInfo(
        latitude=settings.location_latitude,
        longitude=settings.location_longitude,
    )
    try:
        s = sun(loc.observer, date=now_local.date(), tzinfo=tz)
        sunrise_str = s["sunrise"].strftime("%H:%M")
        sunset_str = s["sunset"].strftime("%H:%M")
        is_daylight = s["sunrise"] <= now_local <= s["sunset"]
    except Exception:
        # Polar edge cases — sun never rises/sets
        sunrise_str = None
        sunset_str = None
        is_daylight = None

    return {
        "utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "local": now_local.isoformat(),
        "date": now_local.strftime("%Y-%m-%d"),
        "day_of_week": now_local.strftime("%A"),
        "timezone": settings.location_timezone,
        "sunrise": sunrise_str,
        "sunset": sunset_str,
        "is_daylight": is_daylight,
    }


# --------------- /tools/remember ---------------

class RememberRequest(BaseModel):
    content: str
    metadata: dict[str, Any] | None = None

    @field_validator("metadata", mode="before")
    @classmethod
    def _parse_metadata(cls, v: Any) -> dict[str, Any] | None:
        """Accept metadata as a JSON string (n8n keypair sends strings)."""
        if v is None or v == "":
            return None
        if isinstance(v, str):
            return json.loads(v)
        return v


@router.post("/remember")
async def remember(
    body: RememberRequest,
    memory_writer: MemoryWriter | None = Depends(get_memory_writer),
) -> JSONResponse:
    """Store a memory directly, bypassing the curator pipeline."""
    if memory_writer is None:
        return JSONResponse(
            status_code=503,
            content={"stored": False, "error": "Memory writer not available"},
        )

    result = await memory_writer.store(body.content, body.metadata)

    if not result.get("stored"):
        return JSONResponse(status_code=502, content=result)

    return JSONResponse(status_code=200, content=result)


# --------------- /tools/discord ---------------

class DiscordRequest(BaseModel):
    message: str
    urgent: bool = False


@router.post("/discord")
async def post_discord(
    body: DiscordRequest,
    discord: DiscordNotifier = Depends(get_discord),
) -> dict[str, Any]:
    """Send a message to Discord via webhook. Agent tool endpoint."""
    result = await discord.send(body.message, urgent=body.urgent)
    return result
