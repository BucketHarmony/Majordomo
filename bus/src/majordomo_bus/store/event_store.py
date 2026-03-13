"""Core event store — publish, query, subscribe."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

import aiosqlite

from majordomo_bus.models.event import (
    Event,
    EventCreate,
    EventResponse,
    EventSummary,
)

log = logging.getLogger(__name__)

Subscriber = Callable[[Event], Awaitable[None]]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _serialize(obj: dict[str, Any] | None) -> str | None:
    return json.dumps(obj) if obj is not None else None


def _deserialize(raw: str | None) -> dict[str, Any] | None:
    return json.loads(raw) if raw else None


def _row_to_event(row: aiosqlite.Row) -> Event:
    keys = row.keys()
    return Event(
        id=row["id"],
        timestamp=datetime.fromisoformat(row["timestamp"]),
        source=row["source"],
        type=row["type"],
        parent_id=row["parent_id"],
        priority=row["priority"],
        snapshot_url=row["snapshot_url"] if "snapshot_url" in keys else None,
        trigger=row["trigger"] if "trigger" in keys else None,
        camera=row["camera"] if "camera" in keys else None,
        agent_id=row["agent_id"] if "agent_id" in keys else None,
        target_agent=row["target_agent"] if "target_agent" in keys else None,
        lod_0=row["lod_0"],
        lod_1=_deserialize(row["lod_1"]),
        lod_2=_deserialize(row["lod_2"]),
        lod_3=_deserialize(row["lod_3"]),
    )


def _event_at_lod(event: Event, lod: int) -> EventResponse:
    if lod == 0:
        data = event.lod_0
    elif lod == 1:
        data = event.lod_1 or event.lod_0
    elif lod == 2:
        data = event.lod_2 or event.lod_1 or event.lod_0
    else:
        data = event.lod_3 or event.lod_2 or event.lod_1 or event.lod_0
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
        target_agent=event.target_agent,
        data=data,
    )


class EventStore:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db
        self._subscribers: list[Subscriber] = []

    def subscribe(self, callback: Subscriber) -> None:
        self._subscribers.append(callback)

    # -- Publish ---------------------------------------------------------------

    async def publish(self, create: EventCreate) -> Event:
        event = Event(
            id=str(uuid.uuid4()),
            timestamp=_now(),
            **create.model_dump(),
        )
        await self._db.execute(
            "INSERT INTO events (id, timestamp, source, type, parent_id, priority, "
            "snapshot_url, trigger, camera, agent_id, target_agent, lod_0, lod_1, lod_2, lod_3) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                event.id,
                event.timestamp.isoformat(),
                event.source.value,
                event.type.value,
                event.parent_id,
                event.priority.value,
                event.snapshot_url,
                event.trigger,
                event.camera,
                event.agent_id,
                event.target_agent,
                event.lod_0,
                _serialize(event.lod_1),
                _serialize(event.lod_2),
                _serialize(event.lod_3),
            ),
        )
        await self._db.commit()

        for sub in self._subscribers:
            try:
                await sub(event)
            except Exception:
                log.exception("Subscriber error (event %s)", event.id)

        return event

    # -- Single event ----------------------------------------------------------

    async def get_event(self, event_id: str, lod: int = 0) -> EventResponse | None:
        rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        )
        if not rows:
            return None
        return _event_at_lod(_row_to_event(rows[0]), lod)

    # -- Log query -------------------------------------------------------------

    async def get_log(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        source: str | None = None,
        type: str | None = None,
        priority: str | None = None,
        trigger: str | None = None,
        lod: int = 0,
        limit: int = 100,
        order: str = "asc",
    ) -> list[EventResponse]:
        clauses: list[str] = []
        params: list[Any] = []

        if since:
            clauses.append("timestamp >= ?")
            params.append(since.isoformat())
        if until:
            clauses.append("timestamp <= ?")
            params.append(until.isoformat())
        if source:
            clauses.append("source = ?")
            params.append(source)
        if type:
            clauses.append("type = ?")
            params.append(type)
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        if trigger:
            if trigger == "autonomous":
                clauses.append("trigger IS NOT NULL AND trigger != 'human'")
            else:
                clauses.append("trigger = ?")
                params.append(trigger)

        where = " AND ".join(clauses) if clauses else "1=1"
        direction = "DESC" if order.lower() == "desc" else "ASC"
        sql = f"SELECT * FROM events WHERE {where} ORDER BY timestamp {direction}, rowid {direction} LIMIT ?"
        params.append(limit)

        rows = await self._db.execute_fetchall(sql, params)
        return [_event_at_lod(_row_to_event(r), lod) for r in rows]

    # -- Content search --------------------------------------------------------

    async def search(
        self,
        *,
        query: str,
        search_lod1: bool = False,
        since: datetime | None = None,
        until: datetime | None = None,
        source: str | None = None,
        type: str | None = None,
        priority: str | None = None,
        trigger: str | None = None,
        lod: int = 0,
        limit: int = 100,
        order: str = "desc",
    ) -> list[EventResponse]:
        clauses: list[str] = []
        params: list[Any] = []

        pattern = f"%{query}%"
        if search_lod1:
            clauses.append("(lod_0 LIKE ? OR lod_1 LIKE ?)")
            params.extend([pattern, pattern])
        else:
            clauses.append("lod_0 LIKE ?")
            params.append(pattern)

        if since:
            clauses.append("timestamp >= ?")
            params.append(since.isoformat())
        if until:
            clauses.append("timestamp <= ?")
            params.append(until.isoformat())
        if source:
            clauses.append("source = ?")
            params.append(source)
        if type:
            clauses.append("type = ?")
            params.append(type)
        if priority:
            clauses.append("priority = ?")
            params.append(priority)
        if trigger:
            if trigger == "autonomous":
                clauses.append("trigger IS NOT NULL AND trigger != 'human'")
            else:
                clauses.append("trigger = ?")
                params.append(trigger)

        where = " AND ".join(clauses)
        direction = "DESC" if order.lower() == "desc" else "ASC"
        sql = f"SELECT * FROM events WHERE {where} ORDER BY timestamp {direction}, rowid {direction} LIMIT ?"
        params.append(limit)

        rows = await self._db.execute_fetchall(sql, params)
        return [_event_at_lod(_row_to_event(r), lod) for r in rows]

    # -- Causal chain ----------------------------------------------------------

    async def get_chain(self, event_id: str) -> list[EventResponse]:
        """Walk parent_id links to build causal chain, return root→leaf order."""
        chain: list[Event] = []
        current_id: str | None = event_id

        while current_id:
            rows = await self._db.execute_fetchall(
                "SELECT * FROM events WHERE id = ?", (current_id,)
            )
            if not rows:
                break
            event = _row_to_event(rows[0])
            chain.append(event)
            current_id = event.parent_id

        chain.reverse()

        # Also find children of the original event
        children = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE parent_id = ? ORDER BY timestamp ASC",
            (event_id,),
        )
        seen = {e.id for e in chain}
        for r in children:
            evt = _row_to_event(r)
            if evt.id not in seen:
                chain.append(evt)

        return [_event_at_lod(e, 1) for e in chain]

    # -- Chain counting --------------------------------------------------------

    async def count_chain_events(self, event_id: str, event_type: str) -> int:
        """Walk parent_id chain upward and count events matching the given type."""
        count = 0
        current_id: str | None = event_id

        while current_id:
            rows = await self._db.execute_fetchall(
                "SELECT * FROM events WHERE id = ?", (current_id,)
            )
            if not rows:
                break
            event = _row_to_event(rows[0])
            if event.type.value == event_type:
                count += 1
            current_id = event.parent_id

        return count

    # -- Gap summary -----------------------------------------------------------

    async def get_summary(self, since: datetime) -> EventSummary:
        now = _now()
        rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE timestamp >= ? ORDER BY timestamp ASC",
            (since.isoformat(),),
        )
        events = [_row_to_event(r) for r in rows]

        by_source: dict[str, int] = {}
        by_type: dict[str, int] = {}
        notable: list[dict[str, Any]] = []

        for e in events:
            by_source[e.source.value] = by_source.get(e.source.value, 0) + 1
            by_type[e.type.value] = by_type.get(e.type.value, 0) + 1
            if e.priority.value in ("notable", "urgent"):
                notable.append({
                    "id": e.id,
                    "timestamp": e.timestamp.isoformat(),
                    "source": e.source.value,
                    "type": e.type.value,
                    "summary": e.lod_0,
                })

        # Current sensor snapshot (all cameras)
        all_cameras = await self.get_current_all(lod=1)
        if all_cameras:
            current_sensor = {
                cam or "default": resp.data for cam, resp in all_cameras.items()
            }
        else:
            current_sensor = None

        return EventSummary(
            since=since,
            until=now,
            elapsed_seconds=(now - since).total_seconds(),
            total_events=len(events),
            by_source=by_source,
            by_type=by_type,
            notable_events=notable,
            current_sensor=current_sensor,
        )

    # -- Current sensor state --------------------------------------------------

    async def get_current(self, lod: int = 1, camera: str | None = None) -> EventResponse | None:
        if camera:
            rows = await self._db.execute_fetchall(
                "SELECT * FROM events WHERE source = 'sensor' AND type = 'sensor_reading' "
                "AND camera = ? ORDER BY timestamp DESC, rowid DESC LIMIT 1",
                (camera,),
            )
        else:
            rows = await self._db.execute_fetchall(
                "SELECT * FROM events WHERE source = 'sensor' AND type = 'sensor_reading' "
                "ORDER BY timestamp DESC, rowid DESC LIMIT 1"
            )
        if not rows:
            return None
        return _event_at_lod(_row_to_event(rows[0]), lod)

    async def get_current_all(self, lod: int = 1) -> dict[str | None, EventResponse]:
        """Return the latest sensor reading per camera."""
        rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE source = 'sensor' AND type = 'sensor_reading' "
            "ORDER BY timestamp DESC, rowid DESC LIMIT 20"
        )
        seen: dict[str | None, EventResponse] = {}
        for r in rows:
            event = _row_to_event(r)
            if event.camera not in seen:
                seen[event.camera] = _event_at_lod(event, lod)
        return seen

    async def get_current_all_multi_lod(self) -> dict[str | None, dict[str, Any]]:
        """Return latest sensor reading per camera with lod_0, lod_1, and lod_2."""
        rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE source = 'sensor' AND type = 'sensor_reading' "
            "ORDER BY timestamp DESC, rowid DESC LIMIT 20"
        )
        seen: dict[str | None, dict[str, Any]] = {}
        for r in rows:
            event = _row_to_event(r)
            if event.camera not in seen:
                seen[event.camera] = {
                    "summary": event.lod_0,
                    "data": event.lod_1,
                    "detail": event.lod_2,
                    "timestamp": event.timestamp.isoformat(),
                    "camera": event.camera,
                    "snapshot_url": event.snapshot_url,
                }
        return seen

    # -- Recent observations ---------------------------------------------------

    async def get_recent_observations(self, since: datetime, limit: int = 10) -> list[dict[str, Any]]:
        """Return recent sensor observation events (person_entered, motion_surge, etc.)."""
        rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE source = 'sensor' AND type = 'observation' "
            "AND timestamp >= ? ORDER BY timestamp DESC, rowid DESC LIMIT ?",
            (since.isoformat(), limit),
        )
        results: list[dict[str, Any]] = []
        for r in rows:
            event = _row_to_event(r)
            results.append({
                "summary": event.lod_0,
                "data": event.lod_1,
                "timestamp": event.timestamp.isoformat(),
                "camera": event.camera,
                "priority": event.priority.value,
            })
        return results

    # -- Temporal context ------------------------------------------------------

    async def get_context(
        self, event_id: str, window_seconds: int = 300
    ) -> list[EventResponse]:
        rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        )
        if not rows:
            return []
        center = _row_to_event(rows[0])
        from datetime import timedelta

        t_start = center.timestamp - timedelta(seconds=window_seconds)
        t_end = center.timestamp + timedelta(seconds=window_seconds)

        context_rows = await self._db.execute_fetchall(
            "SELECT * FROM events WHERE timestamp >= ? AND timestamp <= ? "
            "ORDER BY timestamp ASC",
            (t_start.isoformat(), t_end.isoformat()),
        )
        return [_event_at_lod(_row_to_event(r), 0) for r in context_rows]

    # -- Stats -----------------------------------------------------------------

    async def get_event_count(self) -> int:
        rows = await self._db.execute_fetchall("SELECT COUNT(*) as cnt FROM events")
        return rows[0][0] if rows else 0

    async def get_last_event_timestamp(self) -> datetime | None:
        rows = await self._db.execute_fetchall(
            "SELECT timestamp FROM events ORDER BY timestamp DESC, rowid DESC LIMIT 1"
        )
        if not rows:
            return None
        return datetime.fromisoformat(rows[0][0])
