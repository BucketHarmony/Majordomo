"""Bus routes — /bus/* endpoints for events, log, chain, summary, current, chat, context."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from majordomo_bus.deps import get_chat_store, get_event_store
from majordomo_bus.models.event import (
    ChatPair,
    EventCreate,
    EventResponse,
    EventSource,
    EventSummary,
    EventType,
    Priority,
)
from majordomo_bus.store.chat_store import ChatStore
from majordomo_bus.store.event_store import EventStore

log = logging.getLogger(__name__)

router = APIRouter(prefix="/bus")


@router.post("/event", response_model=EventResponse)
async def publish_event(
    body: EventCreate,
    store: EventStore = Depends(get_event_store),
) -> EventResponse:
    event = await store.publish(body)
    return EventResponse(
        id=event.id,
        timestamp=event.timestamp,
        source=event.source,
        type=event.type,
        parent_id=event.parent_id,
        priority=event.priority,
        snapshot_url=event.snapshot_url,
        trigger=event.trigger,
        camera=event.camera,
        agent_id=event.agent_id,
        data=event.lod_0,
    )


@router.get("/event/{event_id}", response_model=EventResponse)
async def get_event(
    event_id: str,
    lod: int = Query(0, ge=0, le=3),
    store: EventStore = Depends(get_event_store),
) -> EventResponse:
    result = await store.get_event(event_id, lod=lod)
    if not result:
        raise HTTPException(404, "Event not found")
    return result


@router.get("/log", response_model=list[EventResponse])
async def get_log(
    since: datetime | None = None,
    until: datetime | None = None,
    source: str | None = None,
    type: str | None = None,
    priority: str | None = None,
    trigger: str | None = Query(None, description="Filter by trigger: human, watcher, scheduler, heartbeat, autonomous (= all non-human)"),
    lod: int = Query(0, ge=0, le=3),
    limit: int = Query(100, ge=1, le=1000),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    store: EventStore = Depends(get_event_store),
) -> list[EventResponse]:
    return await store.get_log(
        since=since,
        until=until,
        source=source,
        type=type,
        priority=priority,
        trigger=trigger,
        lod=lod,
        limit=limit,
        order=order,
    )


@router.get("/search", response_model=list[EventResponse])
async def search_events(
    q: str = Query(..., min_length=1, max_length=200),
    search_lod1: bool = Query(False),
    since: datetime | None = None,
    until: datetime | None = None,
    source: str | None = None,
    type: str | None = None,
    priority: str | None = None,
    trigger: str | None = Query(None, description="Filter by trigger: human, watcher, scheduler, heartbeat, autonomous (= all non-human)"),
    lod: int = Query(0, ge=0, le=3),
    limit: int = Query(50, ge=1, le=500),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    store: EventStore = Depends(get_event_store),
) -> list[EventResponse]:
    return await store.search(
        query=q,
        search_lod1=search_lod1,
        since=since,
        until=until,
        source=source,
        type=type,
        priority=priority,
        trigger=trigger,
        lod=lod,
        limit=limit,
        order=order,
    )


@router.get("/chain/{event_id}", response_model=list[EventResponse])
async def get_chain(
    event_id: str,
    store: EventStore = Depends(get_event_store),
) -> list[EventResponse]:
    chain = await store.get_chain(event_id)
    if not chain:
        raise HTTPException(404, "Event not found")
    return chain


@router.get("/summary", response_model=EventSummary)
async def get_summary(
    since: datetime | None = None,
    store: EventStore = Depends(get_event_store),
) -> EventSummary:
    if since is None:
        since = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return await store.get_summary(since)


@router.get("/current/all")
async def get_current_all(
    lod: int = Query(1, ge=0, le=3),
    store: EventStore = Depends(get_event_store),
) -> dict[str, Any]:
    cameras = await store.get_current_all(lod=lod)
    if not cameras:
        return {"cameras": {}}
    return {"cameras": {cam or "default": resp.model_dump() for cam, resp in cameras.items()}}


@router.get("/current")
async def get_current(
    lod: int = Query(1, ge=0, le=3),
    camera: str | None = Query(None, description="Filter by camera name"),
    store: EventStore = Depends(get_event_store),
) -> dict[str, Any]:
    result = await store.get_current(lod=lod, camera=camera)
    if not result:
        return {"status": "no_sensor_data"}
    return result.model_dump()


@router.get("/snapshot")
async def get_snapshot(
    camera: str | None = Query(None),
    store: EventStore = Depends(get_event_store),
) -> Response:
    """Proxy the latest camera snapshot image.

    Fetches the snapshot_url from the most recent sensor_reading,
    translates localhost → host.docker.internal for Docker networking,
    and returns the raw image bytes.
    """
    result = await store.get_current(lod=0, camera=camera)
    if not result or not result.snapshot_url:
        raise HTTPException(404, "No snapshot available")

    # Translate localhost URLs for Docker networking
    url = re.sub(
        r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        lambda m: f"http://host.docker.internal{m.group(2) or ''}",
        result.snapshot_url,
    )

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            upstream = await client.get(url)
            upstream.raise_for_status()
    except httpx.TimeoutException:
        raise HTTPException(504, "Snapshot fetch timed out")
    except httpx.HTTPError:
        raise HTTPException(502, "Failed to fetch snapshot from sensor server")

    content_type = upstream.headers.get("content-type", "image/jpeg")
    return Response(content=upstream.content, media_type=content_type)


@router.get("/chat", response_model=list[ChatPair])
async def get_chat(
    last: int = Query(10, ge=1, le=100),
    agent_id: str | None = Query(None),
    chat_store: ChatStore = Depends(get_chat_store),
) -> list[ChatPair]:
    return await chat_store.get_chat_history(last=last, agent_id=agent_id)


@router.get("/context/{event_id}", response_model=list[EventResponse])
async def get_context(
    event_id: str,
    window: int = Query(300, ge=10, le=3600, description="Window in seconds"),
    store: EventStore = Depends(get_event_store),
) -> list[EventResponse]:
    return await store.get_context(event_id, window_seconds=window)


# --- Agent Context (single endpoint for n8n/agent integration) ---


class AgentContextRequest(BaseModel):
    """Request body for POST /bus/agent-context."""

    message: Optional[str] = None
    agent_id: Optional[str] = None
    source: str = "dashboard"
    type: str = "chat_message"
    priority: str = "routine"
    event_id: Optional[str] = None
    from_agent: Optional[str] = None
    memory_query: Optional[str] = None
    chat_last: int = Field(10, ge=1, le=100)
    memory_limit: int = Field(10, ge=1, le=20)


@router.post("/agent-context")
async def agent_context(
    body: AgentContextRequest,
    request: Request,
    store: EventStore = Depends(get_event_store),
    chat_store: ChatStore = Depends(get_chat_store),
) -> dict[str, Any]:
    """All-in-one context endpoint for agent integration.

    Optionally publishes a human message, then returns sensor state,
    chat history, event summary, pending tasks, and relevant memories.
    """
    human_event_id = body.event_id

    # Determine trigger type from request
    _trigger_map = {
        "chat_message": "human",
        "watcher_alert": "watcher",
        "scheduled_wake": "scheduler",
    }
    trigger = _trigger_map.get(body.type, body.type)

    # Publish message to bus if provided
    if body.message:
        if body.type == "chat_message":
            # Human-initiated chat message
            lod_1: dict = {"text": body.message, "channel": body.source}
            if body.agent_id:
                lod_1["addressed_to"] = body.agent_id
            event = await store.publish(EventCreate(
                source=EventSource.HUMAN,
                type=EventType.MESSAGE,
                priority=Priority.ROUTINE,
                trigger="human",
                lod_0=body.message[:100],
                lod_1=lod_1,
            ))
            human_event_id = event.id
        # For non-chat types (watcher_alert, etc.), don't re-publish —
        # the watcher already published the assessment event.

    # Gather context
    current_ev = await store.get_current(lod=1)
    current = current_ev.model_dump() if current_ev else {"status": "no_sensor_data"}

    # Multi-camera context — include summary (lod_0) + structured data (lod_1) + detail (lod_2)
    camera_data = await store.get_current_all_multi_lod()
    current_cameras = {
        cam or "default": data for cam, data in camera_data.items()
    } if camera_data else {}

    chat = await chat_store.get_chat_history(last=body.chat_last, agent_id=body.agent_id)
    chat_dicts = [p.model_dump() for p in chat]

    # Summary since last agent response (not all-time)
    last_resp_rows = await store._db.execute_fetchall(
        "SELECT timestamp FROM events "
        "WHERE source = 'prime_agent' AND type = 'response' "
        "ORDER BY timestamp DESC, rowid DESC LIMIT 1"
    )
    if last_resp_rows:
        since = datetime.fromisoformat(last_resp_rows[0][0])
    else:
        since = datetime.now(timezone.utc) - timedelta(hours=24)
    summary_obj = await store.get_summary(since)
    summary = summary_obj.model_dump()

    # Recent sensor observations (person_entered, motion_surge, etc.)
    observations = await store.get_recent_observations(since=since, limit=10)

    # Tasks
    task_store = getattr(request.app.state, "task_store", None)
    tasks: list[dict[str, Any]] = []
    if task_store:
        raw_tasks = await task_store.list_pending()
        tasks = [t.model_dump() for t in raw_tasks[:20]]

    # Memories
    memories: list[dict[str, Any]] = []
    writer = getattr(request.app.state, "memory_writer", None)
    if writer:
        q = body.memory_query or body.message or "recent events"
        memories = await writer.search(q, limit=body.memory_limit)

    # Build system prompt for non-chat triggers so agent knows it's not the human
    system_prompt = None
    if body.type != "chat_message" and body.message:
        system_prompt = (
            f"[SYSTEM ALERT — {body.type.upper().replace('_', ' ')}] "
            f"The following was triggered automatically by the bus, "
            f"NOT spoken by the user: \"{body.message}\""
        )

    return {
        "human_event_id": human_event_id,
        "type": body.type,
        "trigger": trigger,
        "source": body.source,
        "message": body.message,
        "priority": body.priority,
        "from_agent": body.from_agent,
        "system_prompt": system_prompt,
        "current": current,
        "current_cameras": current_cameras,
        "chat": chat_dicts,
        "summary": summary,
        "observations": observations,
        "tasks": tasks,
        "memories": memories,
    }
