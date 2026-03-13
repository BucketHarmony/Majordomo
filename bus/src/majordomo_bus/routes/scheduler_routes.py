"""Scheduler routes — /scheduler/*."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from majordomo_bus.deps import get_scheduler, get_task_store
from majordomo_bus.models.scheduler import HeartbeatConfig, TaskCreate, TaskResponse
from majordomo_bus.scheduling.scheduler import Scheduler
from majordomo_bus.scheduling.task_store import TaskStore

router = APIRouter(prefix="/scheduler")


@router.post("/task", response_model=TaskResponse)
async def create_task(
    body: TaskCreate,
    task_store: TaskStore = Depends(get_task_store),
) -> TaskResponse:
    return await task_store.create(body)


@router.get("/all", response_model=list[TaskResponse])
async def list_all_tasks(
    status: str | None = Query(None, description="Filter: pending, fired, cancelled, expired"),
    limit: int = Query(100, ge=1, le=500),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    task_store: TaskStore = Depends(get_task_store),
) -> list[TaskResponse]:
    return await task_store.list_all(status=status, limit=limit, order=order)


@router.get("/tasks", response_model=list[TaskResponse])
async def list_tasks(
    task_store: TaskStore = Depends(get_task_store),
) -> list[TaskResponse]:
    return await task_store.list_pending()


@router.get("/task/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: str,
    task_store: TaskStore = Depends(get_task_store),
) -> TaskResponse:
    task = await task_store.get(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    return task


@router.put("/task/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: str,
    body: dict[str, Any],
    task_store: TaskStore = Depends(get_task_store),
) -> TaskResponse:
    result = await task_store.update(task_id, body)
    if not result:
        raise HTTPException(404, "Task not found or not pending")
    return result


@router.delete("/task/{task_id}")
async def cancel_task(
    task_id: str,
    task_store: TaskStore = Depends(get_task_store),
) -> dict[str, str]:
    ok = await task_store.cancel(task_id)
    if not ok:
        raise HTTPException(404, "Task not found or not pending")
    return {"status": "cancelled", "task_id": task_id}


@router.get("/heartbeat", response_model=HeartbeatConfig)
async def get_heartbeat(
    scheduler: Scheduler = Depends(get_scheduler),
) -> HeartbeatConfig:
    return HeartbeatConfig(
        interval_minutes=scheduler.heartbeat_interval_minutes,
        enabled=scheduler.heartbeat_enabled,
    )


@router.put("/heartbeat", response_model=HeartbeatConfig)
async def update_heartbeat(
    body: HeartbeatConfig,
    scheduler: Scheduler = Depends(get_scheduler),
) -> HeartbeatConfig:
    scheduler.heartbeat_interval_minutes = body.interval_minutes
    scheduler.heartbeat_enabled = body.enabled
    return body
