"""Test helper: create an async client with lifespan support."""

from __future__ import annotations

from contextlib import asynccontextmanager

from httpx import ASGITransport, AsyncClient

from majordomo_bus.config import Settings
from majordomo_bus.main import create_app, lifespan


@asynccontextmanager
async def make_client(settings: Settings):
    """Create a test client that properly initializes app state via lifespan."""
    app = create_app(settings)

    async with lifespan(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
