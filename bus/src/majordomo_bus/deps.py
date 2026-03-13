"""FastAPI dependency providers — pull singletons from app.state."""

from __future__ import annotations

from fastapi import Request

from majordomo_bus.config import Settings
from majordomo_bus.db.agent_registry import AgentRegistry
from majordomo_bus.db.config_store import ConfigStore
from majordomo_bus.llm_gateway.cost_logger import CostLogger
from majordomo_bus.llm_gateway.gateway import LLMGateway
from majordomo_bus.memory_curator.memory_writer import MemoryWriter
from majordomo_bus.notifications.discord import DiscordNotifier
from majordomo_bus.notifications.telegram import TelegramNotifier
from majordomo_bus.notifications.webhook import WebhookNotifier
from majordomo_bus.scheduling.scheduler import Scheduler
from majordomo_bus.scheduling.task_store import TaskStore
from majordomo_bus.agent_router import AgentRouter
from majordomo_bus.store.artifact_store import ArtifactStore
from majordomo_bus.store.chat_store import ChatStore
from majordomo_bus.store.event_store import EventStore
from majordomo_bus.watcher.watcher import Watcher


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_event_store(request: Request) -> EventStore:
    return request.app.state.event_store


def get_chat_store(request: Request) -> ChatStore:
    return request.app.state.chat_store


def get_config_store(request: Request) -> ConfigStore:
    return request.app.state.config_store


def get_watcher(request: Request) -> Watcher:
    return request.app.state.watcher


def get_scheduler(request: Request) -> Scheduler:
    return request.app.state.scheduler


def get_task_store(request: Request) -> TaskStore:
    return request.app.state.task_store


def get_gateway(request: Request) -> LLMGateway:
    return request.app.state.gateway


def get_cost_logger(request: Request) -> CostLogger:
    return request.app.state.cost_logger


def get_webhook(request: Request) -> WebhookNotifier:
    return request.app.state.webhook


def get_telegram(request: Request) -> TelegramNotifier:
    return request.app.state.telegram


def get_discord(request: Request) -> DiscordNotifier:
    return request.app.state.discord


def get_memory_writer(request: Request) -> MemoryWriter | None:
    return getattr(request.app.state, "memory_writer", None)


def get_artifact_store(request: Request) -> ArtifactStore | None:
    return getattr(request.app.state, "artifact_store", None)


def get_agent_registry(request: Request) -> AgentRegistry:
    return request.app.state.agent_registry


def get_agent_router(request: Request) -> AgentRouter:
    return request.app.state.agent_router
