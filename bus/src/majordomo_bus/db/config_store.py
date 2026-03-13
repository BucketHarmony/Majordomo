"""Key-value config store backed by SQLite config table."""

from __future__ import annotations

import json
import logging
from typing import Any

import aiosqlite

log = logging.getLogger(__name__)


class ConfigStore:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def get(self, key: str, default: Any = None) -> Any:
        row = await self._db.execute_fetchall(
            "SELECT value FROM config WHERE key = ?", (key,)
        )
        if not row:
            return default
        return json.loads(row[0][0])

    async def set(self, key: str, value: Any) -> None:
        serialized = json.dumps(value)
        await self._db.execute(
            "INSERT INTO config (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, serialized),
        )
        await self._db.commit()

    async def delete(self, key: str) -> None:
        await self._db.execute("DELETE FROM config WHERE key = ?", (key,))
        await self._db.commit()

    async def seed_defaults(self, defaults: dict[str, Any]) -> None:
        """Insert default config values only if they don't already exist."""
        for key, value in defaults.items():
            existing = await self.get(key)
            if existing is None:
                await self.set(key, value)
                log.info("Seeded config default: %s", key)
