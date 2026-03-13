"""E2E test fixtures — live uvicorn server + Playwright browser."""

from __future__ import annotations

import socket
import tempfile
import threading
import time

import httpx
import pytest
import uvicorn

from majordomo_bus.config import Settings
from majordomo_bus.main import create_app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    """Start a real uvicorn server for the entire e2e session."""
    db_file = tmp_path_factory.mktemp("e2e") / "test.db"
    port = _free_port()

    settings = Settings(
        db_path=str(db_file),
        llm_dry_run=True,
        heartbeat_enabled=False,
        watcher_enabled=False,
        anthropic_api_key="test-key",
        host="127.0.0.1",
        port=port,
    )
    app = create_app(settings)

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    # Wait for server to be ready
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base}/health", timeout=2)
            if r.status_code == 200:
                break
        except httpx.ConnectError:
            pass
        time.sleep(0.3)
    else:
        raise RuntimeError("Live server failed to start within 15s")

    yield {"url": base, "port": port}

    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="session")
def seeded_server(live_server):
    """Seed the live server with conversation data for thinking display tests."""
    base = live_server["url"]

    # Pair 1: Human question → Agent response WITH thinking (domo)
    r = httpx.post(f"{base}/bus/event", json={
        "source": "human",
        "type": "message",
        "priority": "routine",
        "trigger": "human",
        "lod_0": "What is the meaning of life?",
        "lod_1": {"text": "What is the meaning of life?"},
    })
    r.raise_for_status()
    human1_id = r.json()["id"]

    r = httpx.post(f"{base}/bus/event", json={
        "source": "prime_agent",
        "type": "response",
        "parent_id": human1_id,
        "priority": "routine",
        "trigger": "human",
        "agent_id": "domo",
        "lod_0": "The meaning of life is 42.",
        "lod_1": {
            "text": "The meaning of life is 42.",
            "thinking": "The user is asking a philosophical question. I should reference Douglas Adams.",
        },
    })
    r.raise_for_status()

    # Pair 2: Human question → Agent response WITHOUT thinking (domo)
    r = httpx.post(f"{base}/bus/event", json={
        "source": "human",
        "type": "message",
        "priority": "routine",
        "trigger": "human",
        "lod_0": "What time is it?",
        "lod_1": {"text": "What time is it?"},
    })
    r.raise_for_status()
    human2_id = r.json()["id"]

    r = httpx.post(f"{base}/bus/event", json={
        "source": "prime_agent",
        "type": "response",
        "parent_id": human2_id,
        "priority": "routine",
        "trigger": "human",
        "agent_id": "domo",
        "lod_0": "It is 3:14 PM.",
        "lod_1": {"text": "It is 3:14 PM."},
    })
    r.raise_for_status()

    # Pair 3: Human question → Agent response WITH thinking (koda)
    r = httpx.post(f"{base}/bus/event", json={
        "source": "human",
        "type": "message",
        "priority": "routine",
        "trigger": "human",
        "lod_0": "Tell me about yourself.",
        "lod_1": {"text": "Tell me about yourself."},
    })
    r.raise_for_status()
    human3_id = r.json()["id"]

    r = httpx.post(f"{base}/bus/event", json={
        "source": "prime_agent",
        "type": "response",
        "parent_id": human3_id,
        "priority": "routine",
        "trigger": "human",
        "agent_id": "koda",
        "lod_0": "I am Koda, a local AI assistant.",
        "lod_1": {
            "text": "I am Koda, a local AI assistant.",
            "thinking": "The user wants to know about me. I should describe my role and capabilities.",
        },
    })
    r.raise_for_status()

    yield live_server


@pytest.fixture(scope="session")
def browser_context_args():
    return {"viewport": {"width": 1280, "height": 900}}
