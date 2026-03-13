"""Async SQLite connection management."""

from __future__ import annotations

import importlib.resources
import logging
from pathlib import Path

import aiosqlite

log = logging.getLogger(__name__)


async def connect(db_path: str) -> aiosqlite.Connection:
    """Open (or create) the SQLite database and apply schema."""
    db = await aiosqlite.connect(db_path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    await db.execute("PRAGMA busy_timeout=5000")

    schema_path = Path(__file__).with_name("schema.sql")
    schema_sql = schema_path.read_text(encoding="utf-8")
    await db.executescript(schema_sql)

    # Migrations for existing databases
    await _migrate(db)

    await db.commit()
    log.info("Database ready: %s", db_path)
    return db


async def _migrate(db: aiosqlite.Connection) -> None:
    """Add columns that may not exist in older databases."""
    existing = {row[1] for row in await db.execute_fetchall("PRAGMA table_info(events)")}
    if "snapshot_url" not in existing:
        await db.execute("ALTER TABLE events ADD COLUMN snapshot_url TEXT")
        log.info("Migration: added snapshot_url column to events")
    if "trigger" not in existing:
        await db.execute("ALTER TABLE events ADD COLUMN trigger TEXT")
        log.info("Migration: added trigger column to events")
    # Always ensure trigger index exists (covers both migration and fresh DBs)
    await db.execute("CREATE INDEX IF NOT EXISTS idx_events_trigger ON events(trigger)")
    if "camera" not in existing:
        await db.execute("ALTER TABLE events ADD COLUMN camera TEXT")
        log.info("Migration: added camera column to events")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_events_camera ON events(camera)")
    if "agent_id" not in existing:
        await db.execute("ALTER TABLE events ADD COLUMN agent_id TEXT")
        log.info("Migration: added agent_id column to events")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_events_agent_id ON events(agent_id)")
    if "target_agent" not in existing:
        await db.execute("ALTER TABLE events ADD COLUMN target_agent TEXT")
        log.info("Migration: added target_agent column to events")
    await db.execute("CREATE INDEX IF NOT EXISTS idx_events_target_agent ON events(target_agent)")

    # Seed default agents if not present
    domo_rows = await db.execute_fetchall("SELECT 1 FROM agents WHERE agent_id = 'domo'")
    if not domo_rows:
        await db.execute(
            "INSERT INTO agents (agent_id, display_name, agent_type, model, wake_url, wake_on, memory_enabled, enabled, config) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("domo", "Domo", "remote", "claude-sonnet-4-5", "",
             '["human_addressed"]', 1, 1,
             '{"avatar":"M","color":"linear-gradient(135deg, #3dd68c, #2ab873)"}'),
        )
        log.info("Migration: seeded default agent 'domo'")

    koda_rows = await db.execute_fetchall("SELECT 1 FROM agents WHERE agent_id = 'koda'")
    if not koda_rows:
        await db.execute(
            "INSERT INTO agents (agent_id, display_name, agent_type, model, wake_url, wake_on, memory_enabled, enabled, config) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("koda", "Koda", "local", "qwen3.5:35b-a3b",
             "http://n8n:5678/webhook/koda",
             '["watcher_alert","scheduled_wake","human_addressed","heartbeat"]', 1, 1,
             '{"avatar":"K","color":"linear-gradient(135deg, #b388ff, #7c4dff)"}'),
        )
        log.info("Migration: seeded agent 'koda'")

    boda_rows = await db.execute_fetchall("SELECT 1 FROM agents WHERE agent_id = 'boda'")
    if not boda_rows:
        await db.execute(
            "INSERT INTO agents (agent_id, display_name, agent_type, model, wake_url, wake_on, memory_enabled, enabled, config) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("boda", "Boda", "local", "qwen3.5:35b-a3b",
             "http://n8n:5678/webhook/boda",
             '["human_addressed","agent_message"]', 1, 1,
             '{"avatar":"B","color":"linear-gradient(135deg, #ff8a65, #e64a19)"}'),
        )
        log.info("Migration: seeded agent 'boda'")

    vice_rows = await db.execute_fetchall("SELECT 1 FROM agents WHERE agent_id = 'vice'")
    if not vice_rows:
        await db.execute(
            "INSERT INTO agents (agent_id, display_name, agent_type, model, wake_url, wake_on, memory_enabled, enabled, config) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("vice", "Vice", "local", "qwen3.5:35b-a3b",
             "http://n8n:5678/webhook/vice",
             '["agent_message","observer"]', 1, 1,
             '{"avatar":"V","color":"linear-gradient(135deg, #78909c, #455a64)"}'),
        )
        log.info("Migration: seeded agent 'vice'")

    # Update existing agents: wake routing, model names, config
    await db.execute(
        "UPDATE agents SET wake_on = ?, config = ? WHERE agent_id = 'domo' AND wake_on != ?",
        ('["human_addressed"]',
         '{"avatar":"M","color":"linear-gradient(135deg, #3dd68c, #2ab873)"}',
         '["human_addressed"]'),
    )
    await db.execute(
        "UPDATE agents SET wake_on = ?, model = ?, config = ? WHERE agent_id = 'koda'",
        ('["watcher_alert","scheduled_wake","human_addressed","heartbeat"]',
         'qwen3.5:35b-a3b',
         '{"avatar":"K","color":"linear-gradient(135deg, #b388ff, #7c4dff)"}'),
    )
    await db.execute(
        "UPDATE agents SET wake_on = ?, model = ?, config = ? WHERE agent_id = 'boda'",
        ('["human_addressed","agent_message"]',
         'qwen3.5:35b-a3b',
         '{"avatar":"B","color":"linear-gradient(135deg, #ff8a65, #e64a19)"}'),
    )
    await db.execute(
        "UPDATE agents SET wake_on = ? WHERE agent_id = 'vice'",
        ('["agent_message","observer"]',),
    )


async def close(db: aiosqlite.Connection) -> None:
    await db.close()
    log.info("Database closed")
