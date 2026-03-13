"""Integration tests for bus routes using TestClient."""

from __future__ import annotations

import httpx
import pytest
import respx

from majordomo_bus.config import Settings
from tests.helpers import make_client


@pytest.fixture
def settings(tmp_path):
    return Settings(
        db_path=str(tmp_path / "test.db"),
        anthropic_api_key="test-key",
        llm_dry_run=True,
        heartbeat_enabled=False,
        watcher_enabled=True,
    )


@pytest.mark.asyncio
async def test_health(settings):
    async with make_client(settings) as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "uptime_seconds" in data


@pytest.mark.asyncio
async def test_publish_and_get_event(settings):
    async with make_client(settings) as client:
        resp = await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 7.8",
            "lod_1": {"motion": 7.8},
        })
        assert resp.status_code == 200
        event_id = resp.json()["id"]

        resp = await client.get(f"/bus/event/{event_id}?lod=0")
        assert resp.status_code == 200
        assert resp.json()["data"] == "Motion 7.8"

        resp = await client.get(f"/bus/event/{event_id}?lod=1")
        assert resp.status_code == 200
        assert resp.json()["data"]["motion"] == 7.8


@pytest.mark.asyncio
async def test_get_log(settings):
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Test 1",
        })
        await client.post("/bus/event", json={
            "source": "watcher",
            "type": "assessment",
            "lod_0": "Test 2",
        })

        resp = await client.get("/bus/log")
        assert resp.status_code == 200
        assert len(resp.json()) >= 2

        resp = await client.get("/bus/log?source=sensor")
        assert resp.status_code == 200


@pytest.mark.asyncio
async def test_summary(settings):
    async with make_client(settings) as client:
        resp = await client.get("/bus/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_events" in data
        assert "by_source" in data


@pytest.mark.asyncio
async def test_chat_empty(settings):
    async with make_client(settings) as client:
        resp = await client.get("/bus/chat?last=10")
        assert resp.status_code == 200
        assert resp.json() == []


@pytest.mark.asyncio
async def test_chat_with_pairs(settings):
    async with make_client(settings) as client:
        r1 = await client.post("/bus/event", json={
            "source": "human",
            "type": "message",
            "lod_0": "Hello",
            "lod_1": {"text": "Hello"},
        })
        msg_id = r1.json()["id"]

        await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": msg_id,
            "lod_0": "Hi there",
            "lod_1": {"text": "Hi there"},
        })

        resp = await client.get("/bus/chat?last=10")
        assert resp.status_code == 200
        pairs = resp.json()
        assert len(pairs) == 1
        assert pairs[0]["human_event"]["data"]["text"] == "Hello"
        assert pairs[0]["response_event"]["data"]["text"] == "Hi there"


@pytest.mark.asyncio
async def test_current_no_sensor(settings):
    async with make_client(settings) as client:
        resp = await client.get("/bus/current")
        assert resp.status_code == 200
        assert resp.json()["status"] == "no_sensor_data"


@pytest.mark.asyncio
async def test_current_all(settings):
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "webcam",
            "lod_0": "[TEST] Webcam",
            "lod_1": {"motion": 3.2, "person_count": 1},
        })
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "oakd",
            "lod_0": "[TEST] OAK-D",
            "lod_1": {"motion": 2.1, "depth_mm": 2100},
        })

        resp = await client.get("/bus/current/all")
        assert resp.status_code == 200
        data = resp.json()
        assert "cameras" in data
        assert "webcam" in data["cameras"]
        assert "oakd" in data["cameras"]
        assert data["cameras"]["webcam"]["camera"] == "webcam"
        assert data["cameras"]["oakd"]["camera"] == "oakd"


@pytest.mark.asyncio
async def test_current_with_camera_param(settings):
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "webcam",
            "lod_0": "[TEST] Webcam",
            "lod_1": {"motion": 3.2},
        })
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "oakd",
            "lod_0": "[TEST] OAK-D",
            "lod_1": {"motion": 2.1},
        })

        resp = await client.get("/bus/current?camera=webcam")
        assert resp.status_code == 200
        data = resp.json()
        assert data["camera"] == "webcam"
        assert data["data"]["motion"] == 3.2

        resp = await client.get("/bus/current?camera=nonexistent")
        assert resp.status_code == 200
        assert resp.json()["status"] == "no_sensor_data"


@pytest.mark.asyncio
async def test_agent_context_includes_cameras(settings):
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "webcam",
            "lod_0": "[TEST] Webcam",
            "lod_1": {"motion": 3.2},
        })
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "oakd",
            "lod_0": "[TEST] OAK-D",
            "lod_1": {"motion": 2.1},
        })

        resp = await client.post("/bus/agent-context", json={
            "message": "[TEST] Hello",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "current_cameras" in data
        assert "webcam" in data["current_cameras"]
        assert "oakd" in data["current_cameras"]


@pytest.mark.asyncio
async def test_agent_context_includes_observations(settings):
    async with make_client(settings) as client:
        # Publish a sensor observation event
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "observation",
            "camera": "webcam",
            "priority": "notable",
            "lod_0": "[TEST] person_entered: 1 person detected",
            "lod_1": {"event_type": "person_entered", "person_count": 1},
        })

        resp = await client.post("/bus/agent-context", json={
            "message": "[TEST] What's happening?",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "observations" in data
        assert len(data["observations"]) >= 1
        assert "person_entered" in data["observations"][0]["summary"]


@pytest.mark.asyncio
async def test_agent_context_camera_data_has_summary(settings):
    async with make_client(settings) as client:
        # Publish a v8-style sensor event with rich lod_0
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "camera": "webcam",
            "lod_0": "[TEST] [webcam:heartbeat] Motion 0.0, 1 person (bucket, upper body only), 225 lux, GPU 42C",
            "lod_1": {"motion": 0.0, "person_count": 1, "lux": 225, "gpu_temp": 42},
            "lod_2": {"poses": [{"id": 1, "state": "sitting"}]},
        })

        resp = await client.post("/bus/agent-context", json={
            "message": "[TEST] Status check",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "current_cameras" in data
        assert "webcam" in data["current_cameras"]
        cam = data["current_cameras"]["webcam"]
        assert "summary" in cam
        assert "[webcam:heartbeat]" in cam["summary"]
        assert "data" in cam
        assert cam["data"]["person_count"] == 1
        assert "detail" in cam
        assert cam["detail"]["poses"][0]["state"] == "sitting"


@pytest.mark.asyncio
async def test_agent_context_with_agent_id(settings):
    """agent_id flows through agent-context and filters chat history."""
    async with make_client(settings) as client:
        # Create a conversation with agent_id
        r1 = await client.post("/bus/event", json={
            "source": "human",
            "type": "message",
            "lod_0": "[TEST] Hello agents",
            "lod_1": {"text": "[TEST] Hello agents"},
        })
        msg_id = r1.json()["id"]

        await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": msg_id,
            "agent_id": "koda",
            "lod_0": "[TEST] Hi from Koda",
            "lod_1": {"text": "[TEST] Hi from Koda"},
        })

        # Request context with agent_id=koda
        resp = await client.post("/bus/agent-context", json={
            "message": "[TEST] Context check",
            "agent_id": "koda",
        })
        assert resp.status_code == 200
        data = resp.json()
        # Chat should include the koda response
        assert len(data["chat"]) >= 1


@pytest.mark.asyncio
async def test_watcher_fires_on_high_motion(settings):
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 20",
            "lod_1": {"motion": 20.0, "motion_baseline": 5.0},
        })

        resp = await client.get("/bus/log?source=watcher&type=assessment")
        assert resp.status_code == 200
        assessments = resp.json()
        assert len(assessments) >= 1
        assert "Motion spike" in assessments[0]["data"]


# --- Snapshot proxy endpoint tests ---

FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100  # minimal JPEG header


@pytest.mark.asyncio
async def test_snapshot_no_sensor_data(settings):
    """404 when no sensor events exist."""
    async with make_client(settings) as client:
        resp = await client.get("/bus/snapshot")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_snapshot_no_url(settings):
    """404 when sensor event exists but has no snapshot_url."""
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 3.0",
            "lod_1": {"motion": 3.0},
        })
        resp = await client.get("/bus/snapshot")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_snapshot_success(settings):
    """200 with image bytes when snapshot_url is available."""
    async with respx.mock(assert_all_mocked=False) as mock:
        mock.get("http://host.docker.internal:9100/snapshot").mock(
            return_value=httpx.Response(200, content=FAKE_JPEG, headers={"content-type": "image/jpeg"}),
        )
        async with make_client(settings) as client:
            await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "snapshot_url": "http://localhost:9100/snapshot",
                "lod_0": "Motion 3.0",
                "lod_1": {"motion": 3.0},
            })
            resp = await client.get("/bus/snapshot")
            assert resp.status_code == 200
            assert resp.headers["content-type"] == "image/jpeg"
            assert resp.content == FAKE_JPEG


@pytest.mark.asyncio
async def test_snapshot_url_translation(settings):
    """localhost in snapshot_url is translated to host.docker.internal."""
    async with respx.mock(assert_all_mocked=False) as mock:
        route = mock.get("http://host.docker.internal:9100/snapshot").mock(
            return_value=httpx.Response(200, content=FAKE_JPEG, headers={"content-type": "image/jpeg"}),
        )
        async with make_client(settings) as client:
            await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "snapshot_url": "http://127.0.0.1:9100/snapshot",
                "lod_0": "Motion 3.0",
                "lod_1": {"motion": 3.0},
            })
            resp = await client.get("/bus/snapshot")
            assert resp.status_code == 200
            assert route.called


@pytest.mark.asyncio
async def test_snapshot_timeout(settings):
    """504 when upstream fetch times out."""
    async with respx.mock(assert_all_mocked=False) as mock:
        mock.get("http://host.docker.internal:9100/snapshot").mock(
            side_effect=httpx.ReadTimeout("timed out"),
        )
        async with make_client(settings) as client:
            await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "snapshot_url": "http://localhost:9100/snapshot",
                "lod_0": "Motion 3.0",
                "lod_1": {"motion": 3.0},
            })
            resp = await client.get("/bus/snapshot")
            assert resp.status_code == 504


@pytest.mark.asyncio
async def test_snapshot_camera_filter(settings):
    """Camera query param filters to the correct camera's snapshot."""
    async with respx.mock(assert_all_mocked=False) as mock:
        mock.get("http://host.docker.internal:9100/snapshot?camera=oakd").mock(
            return_value=httpx.Response(200, content=FAKE_JPEG, headers={"content-type": "image/jpeg"}),
        )
        async with make_client(settings) as client:
            await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "camera": "webcam",
                "snapshot_url": "http://localhost:9100/snapshot?camera=webcam",
                "lod_0": "Webcam",
                "lod_1": {"motion": 1.0},
            })
            await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "camera": "oakd",
                "snapshot_url": "http://localhost:9100/snapshot?camera=oakd",
                "lod_0": "OAK-D",
                "lod_1": {"motion": 2.0},
            })
            resp = await client.get("/bus/snapshot?camera=oakd")
            assert resp.status_code == 200
            assert resp.content == FAKE_JPEG
