"""Tests for Scheduler and TaskStore."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from majordomo_bus.models.scheduler import TaskCreate, TaskStatus


@pytest.mark.asyncio
async def test_create_task(task_store):
    task = await task_store.create(TaskCreate(
        wake_at=datetime.now(timezone.utc) + timedelta(hours=1),
        reason="Morning check-in",
        priority="routine",
    ))
    assert task.task_id
    assert task.reason == "Morning check-in"
    assert task.status == TaskStatus.PENDING


@pytest.mark.asyncio
async def test_create_task_with_interval(task_store):
    task = await task_store.create(TaskCreate(
        wake_in_minutes=30,
        reason="Follow up",
    ))
    assert task.wake_at > datetime.now(timezone.utc)


@pytest.mark.asyncio
async def test_list_pending(task_store):
    await task_store.create(TaskCreate(
        wake_in_minutes=10,
        reason="Task 1",
    ))
    await task_store.create(TaskCreate(
        wake_in_minutes=20,
        reason="Task 2",
    ))
    pending = await task_store.list_pending()
    assert len(pending) == 2


@pytest.mark.asyncio
async def test_cancel_task(task_store):
    task = await task_store.create(TaskCreate(
        wake_in_minutes=60,
        reason="Cancel me",
    ))
    assert await task_store.cancel(task.task_id)
    updated = await task_store.get(task.task_id)
    assert updated.status == TaskStatus.CANCELLED


@pytest.mark.asyncio
async def test_get_due_tasks(task_store):
    # Create a task that's already due
    await task_store.create(TaskCreate(
        wake_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        reason="Overdue",
    ))
    # Create a future task
    await task_store.create(TaskCreate(
        wake_in_minutes=60,
        reason="Future",
    ))

    due = await task_store.get_due_tasks()
    assert len(due) == 1
    assert due[0].reason == "Overdue"


@pytest.mark.asyncio
async def test_mark_fired(task_store):
    task = await task_store.create(TaskCreate(
        wake_in_minutes=1,
        reason="Fire me",
    ))
    await task_store.mark_fired(task.task_id)
    updated = await task_store.get(task.task_id)
    assert updated.status == TaskStatus.FIRED


@pytest.mark.asyncio
async def test_expire_overdue(task_store):
    task = await task_store.create(TaskCreate(
        wake_at=datetime.now(timezone.utc) - timedelta(hours=3),
        reason="Old task",
        expires_in_minutes=60,
    ))
    expired = await task_store.expire_overdue()
    assert expired == 1
    updated = await task_store.get(task.task_id)
    assert updated.status == TaskStatus.EXPIRED
