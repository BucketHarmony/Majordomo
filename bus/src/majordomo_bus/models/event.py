"""Event domain models, enums, and schemas."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class EventSource(str, enum.Enum):
    SENSOR = "sensor"
    HUMAN = "human"
    PRIME_AGENT = "prime_agent"
    WATCHER = "watcher"
    MEMORY_CURATOR = "memory_curator"
    HEARTBEAT = "heartbeat"
    SCHEDULER = "scheduler"
    LLM_GATEWAY = "llm_gateway"


class EventType(str, enum.Enum):
    SENSOR_READING = "sensor_reading"
    MESSAGE = "message"
    RESPONSE = "response"
    ASSESSMENT = "assessment"
    MEMORY_DECISION = "memory_decision"
    PULSE = "pulse"
    SCHEDULED_WAKE = "scheduled_wake"
    LLM_CALL = "llm_call"
    OBSERVATION = "observation"
    QUESTION = "question"
    TASK = "task"
    REFLECTION = "reflection"
    RECALL_QUERY = "recall_query"
    AGENT_MESSAGE = "agent_message"


class Priority(str, enum.Enum):
    ROUTINE = "routine"
    NOTABLE = "notable"
    URGENT = "urgent"


class EventCreate(BaseModel):
    source: EventSource
    type: EventType
    parent_id: str | None = None
    priority: Priority = Priority.ROUTINE
    snapshot_url: str | None = None
    trigger: str | None = None  # what initiated this: human, watcher, scheduler, heartbeat
    camera: str | None = None
    agent_id: str | None = None  # agent identity: domo, local-llama, etc.
    target_agent: str | None = None  # target agent for agent_message routing
    lod_0: str = ""
    lod_1: dict[str, Any] | None = None
    lod_2: dict[str, Any] | None = None
    lod_3: dict[str, Any] | None = None


class Event(BaseModel):
    id: str
    timestamp: datetime
    source: EventSource
    type: EventType
    parent_id: str | None = None
    priority: Priority = Priority.ROUTINE
    snapshot_url: str | None = None
    trigger: str | None = None
    camera: str | None = None
    agent_id: str | None = None
    target_agent: str | None = None
    lod_0: str = ""
    lod_1: dict[str, Any] | None = None
    lod_2: dict[str, Any] | None = None
    lod_3: dict[str, Any] | None = None


class EventResponse(BaseModel):
    """Event returned at a specific LOD level."""
    id: str
    timestamp: datetime
    source: EventSource
    type: EventType
    parent_id: str | None = None
    priority: Priority = Priority.ROUTINE
    snapshot_url: str | None = None
    trigger: str | None = None
    camera: str | None = None
    agent_id: str | None = None
    target_agent: str | None = None
    data: Any = None  # contents depend on requested LOD


class EventSummary(BaseModel):
    """Gap summary returned by /bus/summary."""
    since: datetime
    until: datetime
    elapsed_seconds: float
    total_events: int
    by_source: dict[str, int] = Field(default_factory=dict)
    by_type: dict[str, int] = Field(default_factory=dict)
    notable_events: list[dict[str, Any]] = Field(default_factory=list)
    current_sensor: dict[str, Any] | None = None


class ChatPair(BaseModel):
    """A human message paired with its agent response."""
    human_event: EventResponse
    response_event: EventResponse | None = None
    inline_events: list[EventResponse] = Field(default_factory=list)
