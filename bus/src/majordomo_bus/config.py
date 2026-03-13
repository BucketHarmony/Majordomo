"""Application settings loaded from environment / .env file."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    # --- Database ---
    db_path: str = "majordomo_bus.db"

    # --- Server ---
    host: str = "0.0.0.0"
    port: int = 8300

    # --- Anthropic ---
    anthropic_api_key: str = ""

    # --- LLM Gateway ---
    llm_model: str = "claude-haiku-4-5-20251001"
    llm_max_tokens_per_call: int = 500
    llm_max_tokens_per_hour: int = 50_000
    llm_max_tokens_per_day: int = 500_000
    llm_max_cost_per_day: float = 5.00
    llm_rate_limit_per_minute: int = 5
    llm_queue_max_depth: int = 20
    llm_timeout_seconds: int = 30
    llm_dry_run: bool = False

    # --- Circuit Breaker ---
    cb_failure_threshold: int = 3
    cb_failure_window_seconds: int = 300
    cb_recovery_timeout_seconds: int = 60
    cb_latency_threshold_seconds: int = 10

    # --- Watcher ---
    watcher_enabled: bool = True

    # --- Scheduler ---
    heartbeat_interval_minutes: int = 15
    heartbeat_enabled: bool = True

    # --- Webhooks ---
    webhook_agent_wake_url: str = ""
    webhook_haiku_assessment_url: str = ""

    # --- Memory / Qdrant ---
    ollama_url: str = "http://localhost:11434"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "agent_memories"
    embedding_model: str = "nomic-embed-text"
    memory_vector_size: int = 768

    # --- Location / Time ---
    location_latitude: float = 40.4406     # Pittsburgh
    location_longitude: float = -79.9959
    location_timezone: str = "America/New_York"

    # --- Telegram ---
    telegram_bot_token: str = ""
    telegram_ops_channel_id: str = ""
    telegram_main_chat_id: str = ""

    # --- Discord ---
    discord_webhook_url: str = ""
    discord_urgent_webhook_url: str = ""

    # --- Artifacts ---
    artifacts_root: str = ""
