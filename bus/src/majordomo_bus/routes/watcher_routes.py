"""Watcher config routes — /watcher/*."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from majordomo_bus.deps import get_watcher
from majordomo_bus.watcher.watcher import Watcher

router = APIRouter(prefix="/watcher")


@router.get("/config")
async def get_watcher_config(
    watcher: Watcher = Depends(get_watcher),
) -> dict[str, Any]:
    return watcher.get_config()


@router.put("/config")
async def update_watcher_config(
    body: dict[str, Any],
    watcher: Watcher = Depends(get_watcher),
) -> dict[str, Any]:
    watcher.update_config(body)
    return watcher.get_config()
