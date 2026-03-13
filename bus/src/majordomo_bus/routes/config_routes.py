"""Config routes — /config/* for runtime-mutable settings."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from majordomo_bus.agent_router import AgentRouter
from majordomo_bus.db.agent_registry import AgentRegistry
from majordomo_bus.db.config_store import ConfigStore
from majordomo_bus.deps import get_agent_registry, get_agent_router, get_config_store, get_discord, get_telegram
from majordomo_bus.models.config import (
    AgentChatConfig,
    DashboardConfig,
    DiscordConfig,
    MemoryConfig,
    SubscribersConfig,
    TelegramOpsConfig,
    WebhookConfig,
)
from majordomo_bus.notifications.discord import DiscordNotifier
from majordomo_bus.notifications.telegram import TelegramNotifier

router = APIRouter(prefix="/config")


@router.get("/memory", response_model=MemoryConfig)
async def get_memory_config(
    cs: ConfigStore = Depends(get_config_store),
) -> MemoryConfig:
    data = await cs.get("memory", {})
    return MemoryConfig(**data) if data else MemoryConfig()


@router.put("/memory", response_model=MemoryConfig)
async def set_memory_config(
    body: MemoryConfig,
    cs: ConfigStore = Depends(get_config_store),
) -> MemoryConfig:
    await cs.set("memory", body.model_dump())
    return body


@router.get("/webhooks", response_model=WebhookConfig)
async def get_webhooks(
    cs: ConfigStore = Depends(get_config_store),
) -> WebhookConfig:
    data = await cs.get("webhooks", {})
    return WebhookConfig(**data) if data else WebhookConfig()


@router.put("/webhooks", response_model=WebhookConfig)
async def set_webhooks(
    body: WebhookConfig,
    cs: ConfigStore = Depends(get_config_store),
) -> WebhookConfig:
    await cs.set("webhooks", body.model_dump())
    return body


@router.get("/telegram_ops", response_model=TelegramOpsConfig)
async def get_telegram_ops(
    cs: ConfigStore = Depends(get_config_store),
) -> TelegramOpsConfig:
    data = await cs.get("telegram_ops", {})
    return TelegramOpsConfig(**data) if data else TelegramOpsConfig()


@router.put("/telegram_ops", response_model=TelegramOpsConfig)
async def set_telegram_ops(
    body: TelegramOpsConfig,
    cs: ConfigStore = Depends(get_config_store),
    telegram: TelegramNotifier = Depends(get_telegram),
) -> TelegramOpsConfig:
    await cs.set("telegram_ops", body.model_dump())
    telegram.per_trigger = body.per_trigger
    return body


@router.get("/discord", response_model=DiscordConfig)
async def get_discord_config(
    cs: ConfigStore = Depends(get_config_store),
) -> DiscordConfig:
    data = await cs.get("discord", {})
    return DiscordConfig(**data) if data else DiscordConfig()


@router.put("/discord", response_model=DiscordConfig)
async def set_discord_config(
    body: DiscordConfig,
    cs: ConfigStore = Depends(get_config_store),
    discord: DiscordNotifier = Depends(get_discord),
) -> DiscordConfig:
    await cs.set("discord", body.model_dump())
    discord.webhook_url = body.webhook_url
    discord.urgent_webhook_url = body.urgent_webhook_url
    discord.per_trigger = body.per_trigger
    discord.max_messages_per_hour = body.max_messages_per_hour
    return body


@router.get("/subscribers", response_model=SubscribersConfig)
async def get_subscribers(
    cs: ConfigStore = Depends(get_config_store),
) -> SubscribersConfig:
    data = await cs.get("subscribers", {})
    return SubscribersConfig(**data) if data else SubscribersConfig()


@router.put("/subscribers", response_model=SubscribersConfig)
async def set_subscribers(
    body: SubscribersConfig,
    cs: ConfigStore = Depends(get_config_store),
) -> SubscribersConfig:
    await cs.set("subscribers", body.model_dump())
    return body


# --- Dashboard ---


@router.get("/dashboard", response_model=DashboardConfig)
async def get_dashboard_config(
    cs: ConfigStore = Depends(get_config_store),
) -> DashboardConfig:
    data = await cs.get("dashboard", {})
    return DashboardConfig(**data) if data else DashboardConfig()


@router.put("/dashboard", response_model=DashboardConfig)
async def set_dashboard_config(
    body: DashboardConfig,
    cs: ConfigStore = Depends(get_config_store),
) -> DashboardConfig:
    await cs.set("dashboard", body.model_dump())
    return body


# --- Agent Chat ---


@router.get("/agent-chat", response_model=AgentChatConfig)
async def get_agent_chat_config(
    agent_router: AgentRouter = Depends(get_agent_router),
) -> AgentChatConfig:
    return AgentChatConfig(**agent_router.get_config())


@router.put("/agent-chat", response_model=AgentChatConfig)
async def set_agent_chat_config(
    body: AgentChatConfig,
    cs: ConfigStore = Depends(get_config_store),
    agent_router: AgentRouter = Depends(get_agent_router),
) -> AgentChatConfig:
    data = body.model_dump()
    await cs.set("agent_chat", data)
    await agent_router.apply_config(data)
    return body


# --- Agent Registry ---


@router.get("/agents")
async def list_agents(
    enabled_only: bool = False,
    registry: AgentRegistry = Depends(get_agent_registry),
) -> list[dict[str, Any]]:
    return await registry.list_agents(enabled_only=enabled_only)


@router.get("/agents/{agent_id}")
async def get_agent(
    agent_id: str,
    registry: AgentRegistry = Depends(get_agent_registry),
) -> dict[str, Any]:
    agent = await registry.get_agent(agent_id)
    if not agent:
        raise HTTPException(404, f"Agent '{agent_id}' not found")
    return agent


@router.put("/agents/{agent_id}")
async def register_agent(
    agent_id: str,
    body: dict[str, Any],
    registry: AgentRegistry = Depends(get_agent_registry),
) -> dict[str, Any]:
    return await registry.register(agent_id, body)


@router.delete("/agents/{agent_id}")
async def delete_agent(
    agent_id: str,
    registry: AgentRegistry = Depends(get_agent_registry),
) -> dict[str, str]:
    deleted = await registry.delete(agent_id)
    if not deleted:
        raise HTTPException(404, f"Agent '{agent_id}' not found")
    return {"status": "deleted", "agent_id": agent_id}
