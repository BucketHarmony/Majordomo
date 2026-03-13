"""Rolling chat history — pairs human messages with agent responses."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

import aiosqlite

from majordomo_bus.models.event import ChatPair, EventResponse

log = logging.getLogger(__name__)


def _deser(raw: str | None) -> dict[str, Any] | None:
    return json.loads(raw) if raw else None


def _row_to_response(row: aiosqlite.Row, lod: int = 1) -> EventResponse:
    if lod == 0:
        data = row["lod_0"]
    elif lod == 1:
        data = _deser(row["lod_1"]) or row["lod_0"]
    else:
        data = _deser(row["lod_2"]) or _deser(row["lod_1"]) or row["lod_0"]
    return EventResponse(
        id=row["id"],
        timestamp=datetime.fromisoformat(row["timestamp"]),
        source=row["source"],
        type=row["type"],
        parent_id=row["parent_id"],
        priority=row["priority"],
        data=data,
    )


class ChatStore:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def get_chat_history(self, last: int = 10, agent_id: str | None = None) -> list[ChatPair]:
        """Return the last N conversation pairs (human message + agent response).

        If agent_id is provided, only include responses from that agent.
        Also includes inline recall_query events between pairs.
        """
        # Get human messages
        human_rows = await self._db.execute_fetchall(
            "SELECT * FROM events "
            "WHERE source = 'human' AND type = 'message' "
            "ORDER BY timestamp DESC, rowid DESC LIMIT ?",
            (last,),
        )
        human_rows = list(reversed(human_rows))

        pairs: list[ChatPair] = []
        for h_row in human_rows:
            human_resp = _row_to_response(h_row, lod=1)

            # Find the agent response linked to this message
            if agent_id:
                resp_rows = await self._db.execute_fetchall(
                    "SELECT * FROM events "
                    "WHERE parent_id = ? AND source = 'prime_agent' AND type = 'response' "
                    "AND agent_id = ? ORDER BY timestamp ASC LIMIT 1",
                    (h_row["id"], agent_id),
                )
            else:
                resp_rows = await self._db.execute_fetchall(
                    "SELECT * FROM events "
                    "WHERE parent_id = ? AND source = 'prime_agent' AND type = 'response' "
                    "ORDER BY timestamp ASC LIMIT 1",
                    (h_row["id"],),
                )
            response_resp = _row_to_response(resp_rows[0], lod=1) if resp_rows else None

            # Find inline events (recall queries) linked to this message
            inline_rows = await self._db.execute_fetchall(
                "SELECT * FROM events "
                "WHERE parent_id = ? AND type = 'recall_query' "
                "ORDER BY timestamp ASC",
                (h_row["id"],),
            )
            inline = [_row_to_response(r, lod=1) for r in inline_rows]

            pairs.append(ChatPair(
                human_event=human_resp,
                response_event=response_resp,
                inline_events=inline,
            ))

        return pairs
