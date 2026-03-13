"""Memory Writer — embeds text via Ollama and upserts to Qdrant."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

log = logging.getLogger(__name__)


class MemoryWriter:
    """Handles embedding via Ollama and vector storage in Qdrant."""

    def __init__(
        self,
        ollama_url: str = "http://localhost:11434",
        qdrant_url: str = "http://localhost:6333",
        collection: str = "agent_memories",
        model: str = "nomic-embed-text",
        vector_size: int = 768,
    ) -> None:
        self._ollama_url = ollama_url.rstrip("/")
        self._qdrant_url = qdrant_url.rstrip("/")
        self._collection = collection
        self._model = model
        self._vector_size = vector_size
        self._client = httpx.AsyncClient(timeout=30.0)
        self._ready = False

    async def ensure_collection(self) -> None:
        """Create the Qdrant collection if it doesn't exist."""
        try:
            resp = await self._client.get(
                f"{self._qdrant_url}/collections/{self._collection}"
            )
            if resp.status_code == 200:
                self._ready = True
                log.info("Qdrant collection '%s' exists", self._collection)
            else:
                # Create collection
                resp = await self._client.put(
                    f"{self._qdrant_url}/collections/{self._collection}",
                    json={
                        "vectors": {
                            "size": self._vector_size,
                            "distance": "Cosine",
                        }
                    },
                )
                resp.raise_for_status()
                self._ready = True
                log.info("Created Qdrant collection '%s'", self._collection)

            # Ensure full-text index on content for hybrid search
            await self._ensure_text_index()
        except httpx.HTTPError as exc:
            log.warning("Qdrant not available: %s", exc)
            self._ready = False

    async def _ensure_text_index(self) -> None:
        """Create a full-text payload index on 'content' (idempotent)."""
        try:
            resp = await self._client.put(
                f"{self._qdrant_url}/collections/{self._collection}/index",
                json={
                    "field_name": "content",
                    "field_schema": {
                        "type": "text",
                        "tokenizer": "word",
                        "min_token_len": 2,
                        "max_token_len": 40,
                        "lowercase": True,
                    },
                },
            )
            if resp.status_code in (200, 201):
                log.info("Text index on 'content' ready")
            else:
                log.warning("Text index creation returned %d", resp.status_code)
        except httpx.HTTPError as exc:
            log.warning("Failed to create text index: %s", exc)

    async def _embed(self, text: str) -> list[float] | None:
        """Get embedding vector from Ollama."""
        try:
            resp = await self._client.post(
                f"{self._ollama_url}/api/embeddings",
                json={"model": self._model, "prompt": text},
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("embedding")
        except httpx.HTTPError as exc:
            log.error("Ollama embedding failed: %s", exc)
            return None

    async def store(
        self,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Embed content and upsert to Qdrant. Returns result dict."""
        if not self._ready:
            await self.ensure_collection()
            if not self._ready:
                return {"stored": False, "error": "Qdrant not available"}

        # 1. Embed
        vector = await self._embed(content)
        if vector is None:
            return {"stored": False, "error": "Embedding failed"}

        # 2. Build point
        point_id = int(time.time() * 1000)  # ms timestamp, matches n8n convention
        payload: dict[str, Any] = {
            "content": content,
            "metadata": metadata or {},
        }

        # 3. Upsert
        try:
            resp = await self._client.put(
                f"{self._qdrant_url}/collections/{self._collection}/points",
                json={"points": [{"id": point_id, "vector": vector, "payload": payload}]},
            )
            resp.raise_for_status()
            log.info("Stored memory %d: %.60s...", point_id, content)
            return {"stored": True, "point_id": point_id}
        except httpx.HTTPError as exc:
            log.error("Qdrant upsert failed: %s", exc)
            return {"stored": False, "error": str(exc)}

    async def search(
        self,
        query: str,
        limit: int = 5,
        score_threshold: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Hybrid search: semantic vector search + keyword text match, merged."""
        if not self._ready:
            await self.ensure_collection()
            if not self._ready:
                return []

        vector = await self._embed(query)
        if vector is None:
            return []

        seen: dict[int, dict[str, Any]] = {}

        # 1. Semantic (vector) search
        try:
            body: dict[str, Any] = {
                "vector": vector,
                "limit": limit,
                "with_payload": True,
            }
            if score_threshold > 0:
                body["score_threshold"] = score_threshold

            resp = await self._client.post(
                f"{self._qdrant_url}/collections/{self._collection}/points/search",
                json=body,
            )
            resp.raise_for_status()
            for r in resp.json().get("result", []):
                seen[r["id"]] = {
                    "id": r["id"],
                    "score": r["score"],
                    "content": r.get("payload", {}).get("content", ""),
                    "metadata": r.get("payload", {}).get("metadata", {}),
                }
        except httpx.HTTPError as exc:
            log.error("Qdrant vector search failed: %s", exc)

        # 2. Keyword (full-text) search on content field
        try:
            resp = await self._client.post(
                f"{self._qdrant_url}/collections/{self._collection}/points/scroll",
                json={
                    "filter": {
                        "must": [{
                            "key": "content",
                            "match": {"text": query},
                        }],
                    },
                    "limit": limit,
                    "with_payload": True,
                },
            )
            resp.raise_for_status()
            for pt in resp.json().get("result", {}).get("points", []):
                pid = pt["id"]
                if pid not in seen:
                    # Keyword match not in vector results — boost it in
                    seen[pid] = {
                        "id": pid,
                        "score": 1.0,  # keyword exact match gets top score
                        "content": pt.get("payload", {}).get("content", ""),
                        "metadata": pt.get("payload", {}).get("metadata", {}),
                    }
                else:
                    # Already in results — boost score for keyword match
                    seen[pid]["score"] = min(seen[pid]["score"] + 0.15, 1.0)
        except httpx.HTTPError as exc:
            log.warning("Qdrant keyword search failed: %s", exc)

        # Merge and sort by score descending, return top `limit`
        merged = sorted(seen.values(), key=lambda r: r["score"], reverse=True)
        return merged[:limit]

    async def close(self) -> None:
        await self._client.aclose()
