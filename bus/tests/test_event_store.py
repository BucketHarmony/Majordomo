"""Tests for EventStore."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority


@pytest.mark.asyncio
async def test_publish_and_get(event_store):
    event = await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 7.8, Bucket present",
        lod_1={"motion": 7.8, "person_count": 1},
    ))
    assert event.id
    assert event.source == EventSource.SENSOR
    assert event.lod_0 == "Motion 7.8, Bucket present"

    # Get at LOD 0
    resp = await event_store.get_event(event.id, lod=0)
    assert resp is not None
    assert resp.data == "Motion 7.8, Bucket present"

    # Get at LOD 1
    resp = await event_store.get_event(event.id, lod=1)
    assert resp.data == {"motion": 7.8, "person_count": 1}


@pytest.mark.asyncio
async def test_get_nonexistent(event_store):
    resp = await event_store.get_event("nonexistent")
    assert resp is None


@pytest.mark.asyncio
async def test_get_log_filters(event_store):
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Sensor 1",
    ))
    await event_store.publish(EventCreate(
        source=EventSource.WATCHER,
        type=EventType.ASSESSMENT,
        lod_0="Assessment 1",
        priority=Priority.NOTABLE,
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Sensor 2",
    ))

    # Filter by source
    log = await event_store.get_log(source="sensor")
    assert len(log) == 2

    # Filter by type
    log = await event_store.get_log(type="assessment")
    assert len(log) == 1
    assert log[0].data == "Assessment 1"

    # Filter by priority
    log = await event_store.get_log(priority="notable")
    assert len(log) == 1


@pytest.mark.asyncio
async def test_causal_chain(event_store):
    sensor = await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion spike",
    ))
    assessment = await event_store.publish(EventCreate(
        source=EventSource.WATCHER,
        type=EventType.ASSESSMENT,
        parent_id=sensor.id,
        lod_0="Motion threshold crossed",
    ))
    response = await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=assessment.id,
        lod_0="Agent response",
    ))

    chain = await event_store.get_chain(response.id)
    assert len(chain) == 3
    assert chain[0].id == sensor.id
    assert chain[1].id == assessment.id
    assert chain[2].id == response.id


@pytest.mark.asyncio
async def test_summary(event_store):
    since = datetime.now(timezone.utc) - timedelta(seconds=1)
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Sensor reading",
    ))
    await event_store.publish(EventCreate(
        source=EventSource.WATCHER,
        type=EventType.ASSESSMENT,
        priority=Priority.NOTABLE,
        lod_0="Notable event",
    ))

    summary = await event_store.get_summary(since)
    assert summary.total_events == 2
    assert summary.by_source.get("sensor") == 1
    assert summary.by_source.get("watcher") == 1
    assert len(summary.notable_events) == 1


@pytest.mark.asyncio
async def test_current_sensor(event_store):
    assert await event_store.get_current() is None

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Old reading",
        lod_1={"motion": 5.0},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Latest reading",
        lod_1={"motion": 10.0},
    ))

    current = await event_store.get_current(lod=1)
    assert current is not None
    assert current.data["motion"] == 10.0


@pytest.mark.asyncio
async def test_subscriber_called(event_store):
    received = []

    async def subscriber(event):
        received.append(event)

    event_store.subscribe(subscriber)
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Test",
    ))
    assert len(received) == 1
    assert received[0].lod_0 == "Test"


@pytest.mark.asyncio
async def test_subscriber_error_doesnt_lose_event(event_store):
    async def bad_subscriber(event):
        raise ValueError("boom")

    event_store.subscribe(bad_subscriber)
    event = await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Still works",
    ))
    assert event.id
    resp = await event_store.get_event(event.id)
    assert resp is not None


@pytest.mark.asyncio
async def test_camera_field_persisted(event_store):
    event = await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="webcam",
        lod_0="[TEST] Webcam reading",
        lod_1={"motion": 3.2, "person_count": 1},
    ))
    assert event.camera == "webcam"

    resp = await event_store.get_event(event.id, lod=1)
    assert resp is not None
    assert resp.camera == "webcam"
    assert resp.data["motion"] == 3.2


@pytest.mark.asyncio
async def test_get_current_all_multi_camera(event_store):
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="webcam",
        lod_0="[TEST] Webcam",
        lod_1={"motion": 3.2, "person_count": 1},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="oakd",
        lod_0="[TEST] OAK-D",
        lod_1={"motion": 2.1, "depth_mm": 2100},
    ))

    cameras = await event_store.get_current_all(lod=1)
    assert len(cameras) == 2
    assert "webcam" in cameras
    assert "oakd" in cameras
    assert cameras["webcam"].data["motion"] == 3.2
    assert cameras["oakd"].data["depth_mm"] == 2100


@pytest.mark.asyncio
async def test_get_current_all_deduplicates(event_store):
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="webcam",
        lod_0="[TEST] Old webcam",
        lod_1={"motion": 1.0},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="webcam",
        lod_0="[TEST] New webcam",
        lod_1={"motion": 5.0},
    ))

    cameras = await event_store.get_current_all(lod=1)
    assert len(cameras) == 1
    assert cameras["webcam"].data["motion"] == 5.0


@pytest.mark.asyncio
async def test_get_current_with_camera_filter(event_store):
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="webcam",
        lod_0="[TEST] Webcam",
        lod_1={"motion": 3.2},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="oakd",
        lod_0="[TEST] OAK-D",
        lod_1={"motion": 2.1},
    ))

    result = await event_store.get_current(camera="webcam")
    assert result is not None
    assert result.camera == "webcam"
    assert result.data["motion"] == 3.2

    result = await event_store.get_current(camera="oakd")
    assert result is not None
    assert result.camera == "oakd"

    result = await event_store.get_current(camera="nonexistent")
    assert result is None


@pytest.mark.asyncio
async def test_get_current_all_multi_lod(event_store):
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="webcam",
        lod_0="[TEST] [webcam:heartbeat] Motion 0.0, 1 person, 225 lux",
        lod_1={"motion": 0.0, "person_count": 1, "lux": 225},
        lod_2={"poses": [{"id": 1, "state": "sitting"}], "depth_zones": {"near": 0.8}},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        camera="oakd",
        lod_0="[TEST] [oakd:heartbeat] Motion 1.2, 0 persons",
        lod_1={"motion": 1.2, "person_count": 0},
    ))

    cameras = await event_store.get_current_all_multi_lod()
    assert len(cameras) == 2
    assert "webcam" in cameras
    assert "oakd" in cameras

    wc = cameras["webcam"]
    assert wc["summary"] == "[TEST] [webcam:heartbeat] Motion 0.0, 1 person, 225 lux"
    assert wc["data"]["person_count"] == 1
    assert wc["detail"]["poses"][0]["state"] == "sitting"
    assert wc["camera"] == "webcam"
    assert "timestamp" in wc

    od = cameras["oakd"]
    assert od["summary"] == "[TEST] [oakd:heartbeat] Motion 1.2, 0 persons"
    assert od["detail"] is None  # no lod_2 published


@pytest.mark.asyncio
async def test_get_recent_observations(event_store):
    since = datetime.now(timezone.utc) - timedelta(seconds=1)

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.OBSERVATION,
        camera="webcam",
        priority=Priority.NOTABLE,
        lod_0="[TEST] person_entered: 1 person detected",
        lod_1={"event_type": "person_entered", "person_count": 1},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.OBSERVATION,
        camera="webcam",
        lod_0="[TEST] motion_surge: motion spike to 15.3",
        lod_1={"event_type": "motion_surge", "motion": 15.3},
    ))

    obs = await event_store.get_recent_observations(since=since, limit=10)
    assert len(obs) == 2
    assert obs[0]["summary"].startswith("[TEST]")
    assert obs[0]["camera"] == "webcam"
    assert "timestamp" in obs[0]
    assert "priority" in obs[0]


@pytest.mark.asyncio
async def test_get_recent_observations_excludes_sensor_readings(event_store):
    since = datetime.now(timezone.utc) - timedelta(seconds=1)

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="[TEST] Normal sensor reading",
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.OBSERVATION,
        lod_0="[TEST] person_entered event",
    ))

    obs = await event_store.get_recent_observations(since=since, limit=10)
    assert len(obs) == 1
    assert "person_entered" in obs[0]["summary"]


@pytest.mark.asyncio
async def test_event_count(event_store):
    assert await event_store.get_event_count() == 0
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Test",
    ))
    assert await event_store.get_event_count() == 1


# --- agent_id support ---


@pytest.mark.asyncio
async def test_agent_id_persisted(event_store):
    """Publish with agent_id, verify it round-trips through get_event."""
    event = await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        agent_id="domo",
        lod_0="[TEST] Agent response from domo",
    ))
    assert event.agent_id == "domo"

    resp = await event_store.get_event(event.id, lod=0)
    assert resp is not None
    assert resp.agent_id == "domo"
    assert resp.data == "[TEST] Agent response from domo"


@pytest.mark.asyncio
async def test_agent_id_in_log(event_store):
    """Events with different agent_ids appear in get_log with correct values."""
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        agent_id="domo",
        lod_0="[TEST] Response from domo",
    ))
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        agent_id="local-llama",
        lod_0="[TEST] Response from local-llama",
    ))

    log = await event_store.get_log(source="prime_agent")
    assert len(log) == 2
    agent_ids = {e.agent_id for e in log}
    assert agent_ids == {"domo", "local-llama"}


@pytest.mark.asyncio
async def test_agent_id_defaults_to_none(event_store):
    """Publish without agent_id, verify it defaults to None."""
    event = await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="[TEST] No agent_id set",
    ))
    assert event.agent_id is None

    resp = await event_store.get_event(event.id)
    assert resp is not None
    assert resp.agent_id is None
