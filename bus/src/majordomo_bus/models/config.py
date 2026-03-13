"""Configuration value models for runtime-mutable settings."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class MemoryConfig(BaseModel):
    base_importance_threshold: float = 3.0
    decay_factor: float = 0.5
    max_per_exchange: int = 2
    urgent_override_threshold: float = 9.0
    enabled: bool = True


class WebhookConfig(BaseModel):
    agent_wake_url: str = ""
    haiku_assessment_url: str = ""


class TelegramOpsConfig(BaseModel):
    bot_token: str = ""
    ops_channel_id: str = ""
    main_chat_id: str = ""
    per_trigger: dict[str, str] = Field(default_factory=lambda: {
        "motion_threshold": "log_only",
        "person_state_change": "notify",
        "system_anomaly": "urgent_notify",
        "scheduled_wake": "notify",
        "memory_decision": "log_only",
        "llm_call": "log_only",
        "budget_exceeded": "urgent_notify",
        "circuit_breaker": "urgent_notify",
    })


class DiscordConfig(BaseModel):
    webhook_url: str = ""
    urgent_webhook_url: str = ""
    max_messages_per_hour: int = 30
    per_trigger: dict[str, str] = Field(default_factory=lambda: {
        "motion_threshold": "log_only",
        "person_state_change": "notify",
        "system_anomaly": "urgent_notify",
        "scheduled_wake": "notify",
        "memory_decision": "log_only",
        "llm_call": "log_only",
        "budget_exceeded": "urgent_notify",
        "circuit_breaker": "urgent_notify",
    })


class AgentChatConfig(BaseModel):
    enabled: bool = False
    max_chain_depth: int = 6
    cooldown_seconds: int = 10
    allowed_pairs: list[list[str]] = Field(default_factory=list)


class DashboardConfig(BaseModel):
    webhook_host: str = "localhost"


class SubscriberConfig(BaseModel):
    default_lod: int = 0
    overrides: dict[str, int] = Field(default_factory=dict)


class SubscribersConfig(BaseModel):
    subscribers: dict[str, SubscriberConfig] = Field(default_factory=lambda: {
        "prime_agent": SubscriberConfig(
            default_lod=0,
            overrides={
                "person_state_change": 1,
                "system_anomaly": 2,
                "memory_decision": 1,
            },
        ),
        "telegram_ops": SubscriberConfig(default_lod=0),
    })
