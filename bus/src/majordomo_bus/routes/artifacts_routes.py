"""Artifact knowledge base endpoints — /tools/artifacts/*."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from majordomo_bus.deps import get_artifact_store
from majordomo_bus.store.artifact_store import ArtifactStore

log = logging.getLogger(__name__)

router = APIRouter(prefix="/tools/artifacts")


def _require_available(store: ArtifactStore | None) -> ArtifactStore:
    """Raise 503 if artifact store is not available."""
    if store is None or not store.available:
        raise _unavailable()
    return store


def _unavailable() -> Exception:
    from fastapi import HTTPException
    return HTTPException(status_code=503, detail="Artifact store not available")


# ------------------------------------------------------------------ #
# Models                                                             #
# ------------------------------------------------------------------ #

class WriteRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., max_length=102400)  # 100KB
    commit_message: str | None = None

    @field_validator("path")
    @classmethod
    def _clean_path(cls, v: str) -> str:
        return v.strip()


# ------------------------------------------------------------------ #
# Endpoints                                                          #
# ------------------------------------------------------------------ #

@router.get("/read")
async def read_artifact(
    path: str = Query(..., min_length=1, max_length=500),
    store: ArtifactStore | None = Depends(get_artifact_store),
) -> JSONResponse:
    """Read a single artifact file."""
    store = _require_available(store)
    try:
        content = await store.read(path)
        return JSONResponse(content={"path": path, "content": content})
    except FileNotFoundError:
        return JSONResponse(status_code=404, content={"error": f"Not found: {path}"})
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@router.get("/list")
async def list_artifacts(
    prefix: str = Query("", max_length=500),
    store: ArtifactStore | None = Depends(get_artifact_store),
) -> JSONResponse:
    """List directory contents."""
    store = _require_available(store)
    try:
        entries = await store.list_dir(prefix)
        return JSONResponse(content={"prefix": prefix, "entries": entries})
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@router.post("/write")
async def write_artifact(
    body: WriteRequest,
    store: ArtifactStore | None = Depends(get_artifact_store),
) -> JSONResponse:
    """Write a file and auto-commit."""
    store = _require_available(store)
    try:
        result = await store.write(body.path, body.content, body.commit_message)
        return JSONResponse(content=result)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@router.get("/search")
async def search_artifacts(
    q: str = Query(..., min_length=1, max_length=500),
    prefix: str = Query("", max_length=500),
    limit: int = Query(50, ge=1, le=200),
    store: ArtifactStore | None = Depends(get_artifact_store),
) -> JSONResponse:
    """Search artifact contents using git grep."""
    store = _require_available(store)
    try:
        results = await store.search(q, prefix=prefix, limit=limit)
        return JSONResponse(content={"query": q, "results": results, "count": len(results)})
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@router.get("/index")
async def get_index(
    store: ArtifactStore | None = Depends(get_artifact_store),
) -> JSONResponse:
    """Return the current artifact index."""
    store = _require_available(store)
    try:
        content = await store.read("_meta/index.md")
        return JSONResponse(content={"content": content})
    except FileNotFoundError:
        return JSONResponse(status_code=404, content={"error": "Index not found"})


@router.post("/rebuild-index")
async def rebuild_index(
    store: ArtifactStore | None = Depends(get_artifact_store),
) -> JSONResponse:
    """Rebuild the artifact index from the file tree."""
    store = _require_available(store)
    content = await store.rebuild_index()
    return JSONResponse(content={"content": content, "committed": True})
