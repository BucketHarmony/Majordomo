"""CRUD for scheduler_tasks table."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

import aiosqlite

from majordomo_bus.models.scheduler import TaskCreate, TaskResponse, TaskStatus

log = logging.getLogger(__name__)


def _parse_iso(value: str) -> datetime:
    """Parse ISO-8601 string, handling 'Z' suffix that Python 3.10 rejects."""
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


class TaskStore:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def create(self, task: TaskCreate) -> TaskResponse:
        task_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)

        if task.wake_at:
            wake_at = task.wake_at
        elif task.wake_in_minutes:
            wake_at = now + timedelta(minutes=task.wake_in_minutes)
        else:
            wake_at = now

        expires_at = None
        if task.expires_in_minutes:
            expires_at = wake_at + timedelta(minutes=task.expires_in_minutes)

        await self._db.execute(
            "INSERT INTO scheduler_tasks "
            "(task_id, wake_at, reason, context, priority, recurrence, cron, "
            "created_by, expires_at, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                task_id,
                wake_at.isoformat(),
                task.reason,
                json.dumps(task.context),
                task.priority,
                task.recurrence,
                task.cron,
                task.created_by,
                expires_at.isoformat() if expires_at else None,
                TaskStatus.PENDING.value,
                now.isoformat(),
            ),
        )
        await self._db.commit()

        return TaskResponse(
            task_id=task_id,
            wake_at=wake_at,
            reason=task.reason,
            context=task.context,
            priority=task.priority,
            recurrence=task.recurrence,
            cron=task.cron,
            created_by=task.created_by,
            expires_at=expires_at,
            status=TaskStatus.PENDING,
            created_at=now,
        )

    async def get(self, task_id: str) -> TaskResponse | None:
        rows = await self._db.execute_fetchall(
            "SELECT * FROM scheduler_tasks WHERE task_id = ?", (task_id,)
        )
        if not rows:
            return None
        return self._row_to_response(rows[0])

    async def list_pending(self) -> list[TaskResponse]:
        rows = await self._db.execute_fetchall(
            "SELECT * FROM scheduler_tasks WHERE status = 'pending' "
            "ORDER BY wake_at ASC"
        )
        return [self._row_to_response(r) for r in rows]

    async def list_all(
        self,
        status: str | None = None,
        limit: int = 100,
        order: str = "desc",
    ) -> list[TaskResponse]:
        clauses: list[str] = []
        params: list = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = " AND ".join(clauses) if clauses else "1=1"
        direction = "DESC" if order.lower() == "desc" else "ASC"
        sql = (
            f"SELECT * FROM scheduler_tasks WHERE {where} "
            f"ORDER BY wake_at {direction}, rowid DESC LIMIT ?"
        )
        params.append(limit)
        rows = await self._db.execute_fetchall(sql, params)
        return [self._row_to_response(r) for r in rows]

    async def get_due_tasks(self, now: datetime | None = None) -> list[TaskResponse]:
        if now is None:
            now = datetime.now(timezone.utc)
        rows = await self._db.execute_fetchall(
            "SELECT * FROM scheduler_tasks "
            "WHERE status = 'pending' AND wake_at <= ? "
            "ORDER BY wake_at ASC",
            (now.isoformat(),),
        )
        return [self._row_to_response(r) for r in rows]

    async def mark_fired(self, task_id: str) -> None:
        await self._db.execute(
            "UPDATE scheduler_tasks SET status = ? WHERE task_id = ?",
            (TaskStatus.FIRED.value, task_id),
        )
        await self._db.commit()

    async def cancel(self, task_id: str) -> bool:
        rows = await self._db.execute_fetchall(
            "SELECT status FROM scheduler_tasks WHERE task_id = ?", (task_id,)
        )
        if not rows or rows[0][0] != TaskStatus.PENDING.value:
            return False
        await self._db.execute(
            "UPDATE scheduler_tasks SET status = ? WHERE task_id = ?",
            (TaskStatus.CANCELLED.value, task_id),
        )
        await self._db.commit()
        return True

    async def update(self, task_id: str, updates: dict) -> TaskResponse | None:
        task = await self.get(task_id)
        if not task or task.status != TaskStatus.PENDING:
            return None

        sets: list[str] = []
        params: list = []
        if "wake_at" in updates:
            sets.append("wake_at = ?")
            raw = updates["wake_at"]
            if isinstance(raw, datetime):
                params.append(raw.isoformat())
            else:
                # Normalize to ensure valid isoformat storage
                params.append(_parse_iso(raw).isoformat())
        if "reason" in updates:
            sets.append("reason = ?")
            params.append(updates["reason"])
        if "priority" in updates:
            sets.append("priority = ?")
            params.append(updates["priority"])

        if not sets:
            return task

        params.append(task_id)
        await self._db.execute(
            f"UPDATE scheduler_tasks SET {', '.join(sets)} WHERE task_id = ?",
            params,
        )
        await self._db.commit()
        return await self.get(task_id)

    async def expire_overdue(self, now: datetime | None = None) -> int:
        if now is None:
            now = datetime.now(timezone.utc)
        cursor = await self._db.execute(
            "UPDATE scheduler_tasks SET status = ? "
            "WHERE status = 'pending' AND expires_at IS NOT NULL AND expires_at <= ?",
            (TaskStatus.EXPIRED.value, now.isoformat()),
        )
        await self._db.commit()
        return cursor.rowcount

    def _row_to_response(self, row: aiosqlite.Row) -> TaskResponse:
        return TaskResponse(
            task_id=row["task_id"],
            wake_at=_parse_iso(row["wake_at"]),
            reason=row["reason"],
            context=json.loads(row["context"]) if row["context"] else {},
            priority=row["priority"],
            recurrence=row["recurrence"],
            cron=row["cron"],
            created_by=row["created_by"],
            expires_at=_parse_iso(row["expires_at"]) if row["expires_at"] else None,
            status=TaskStatus(row["status"]),
            created_at=_parse_iso(row["created_at"]),
        )
