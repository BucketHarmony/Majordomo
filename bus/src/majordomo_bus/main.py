"""FastAPI application factory with lifespan management."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from majordomo_bus.config import Settings
from majordomo_bus.db.agent_registry import AgentRegistry
from majordomo_bus.db.config_store import ConfigStore
from majordomo_bus.db.database import close, connect
from majordomo_bus.llm_gateway.budget import BudgetTracker
from majordomo_bus.llm_gateway.circuit_breaker import CircuitBreaker
from majordomo_bus.llm_gateway.cost_logger import CostLogger
from majordomo_bus.llm_gateway.gateway import LLMGateway
from majordomo_bus.llm_gateway.rate_limiter import RateLimiter
from majordomo_bus.memory_curator.curator import MemoryCurator
from majordomo_bus.memory_curator.memory_writer import MemoryWriter
from majordomo_bus.middleware.error_handler import global_exception_handler
from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority
from majordomo_bus.notifications.discord import DiscordNotifier
from majordomo_bus.notifications.telegram import TelegramNotifier
from majordomo_bus.notifications.webhook import WebhookNotifier
from majordomo_bus.routes import artifacts_routes, bus, config_routes, health, llm_routes, memory_routes, scheduler_routes, tools_routes, watcher_routes
from majordomo_bus.store.artifact_store import ArtifactStore
from majordomo_bus.scheduling.scheduler import Scheduler
from majordomo_bus.scheduling.task_store import TaskStore
from majordomo_bus.store.chat_store import ChatStore
from majordomo_bus.store.event_store import EventStore
from majordomo_bus.agent_router import AgentRouter
from majordomo_bus.watcher.watcher import Watcher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings

    # 1. Connect DB
    db = await connect(settings.db_path)
    app.state.db = db

    # 2. Init stores
    config_store = ConfigStore(db)
    await config_store.seed_defaults({
        "memory": {
            "base_importance_threshold": 3.0,
            "decay_factor": 0.5,
            "max_per_exchange": 2,
            "urgent_override_threshold": 9.0,
            "enabled": True,
        },
        "webhooks": {
            "agent_wake_url": settings.webhook_agent_wake_url,
            "haiku_assessment_url": settings.webhook_haiku_assessment_url,
        },
        "telegram_ops": {
            "bot_token": settings.telegram_bot_token,
            "ops_channel_id": settings.telegram_ops_channel_id,
            "main_chat_id": settings.telegram_main_chat_id,
        },
        "discord": {
            "webhook_url": settings.discord_webhook_url,
            "urgent_webhook_url": settings.discord_urgent_webhook_url,
            "max_messages_per_hour": 30,
        },
    })
    app.state.config_store = config_store

    event_store = EventStore(db)
    app.state.event_store = event_store

    chat_store = ChatStore(db)
    app.state.chat_store = chat_store

    agent_registry = AgentRegistry(db)
    app.state.agent_registry = agent_registry

    # 2b. Init Artifact Store (graceful if missing)
    if settings.artifacts_root:
        artifact_store = ArtifactStore(settings.artifacts_root)
        app.state.artifact_store = artifact_store
        if artifact_store.available:
            log.info("Artifact store available at %s", settings.artifacts_root)
        else:
            log.warning("Artifact store configured but not available at %s", settings.artifacts_root)
    else:
        app.state.artifact_store = None
        log.info("Artifact store not configured (ARTIFACTS_ROOT not set)")

    # 3. Init notifications
    webhook_conf = await config_store.get("webhooks", {})
    webhook = WebhookNotifier(
        agent_wake_url=webhook_conf.get("agent_wake_url", settings.webhook_agent_wake_url),
        haiku_assessment_url=webhook_conf.get("haiku_assessment_url", settings.webhook_haiku_assessment_url),
    )
    await webhook.start()
    app.state.webhook = webhook

    tg_conf = await config_store.get("telegram_ops", {})
    telegram = TelegramNotifier(
        bot_token=tg_conf.get("bot_token", settings.telegram_bot_token),
        ops_channel_id=tg_conf.get("ops_channel_id", settings.telegram_ops_channel_id),
        main_chat_id=tg_conf.get("main_chat_id", settings.telegram_main_chat_id),
        per_trigger=tg_conf.get("per_trigger"),
        timezone=settings.location_timezone,
    )
    app.state.telegram = telegram

    discord_conf = await config_store.get("discord", {})
    discord = DiscordNotifier(
        webhook_url=discord_conf.get("webhook_url", settings.discord_webhook_url),
        urgent_webhook_url=discord_conf.get("urgent_webhook_url", settings.discord_urgent_webhook_url),
        per_trigger=discord_conf.get("per_trigger"),
        timezone=settings.location_timezone,
        max_messages_per_hour=discord_conf.get("max_messages_per_hour", 30),
    )
    app.state.discord = discord

    # 4. Init LLM Gateway
    circuit_breaker = CircuitBreaker(
        failure_threshold=settings.cb_failure_threshold,
        failure_window=settings.cb_failure_window_seconds,
        recovery_timeout=settings.cb_recovery_timeout_seconds,
        latency_threshold=settings.cb_latency_threshold_seconds,
    )
    rate_limiter = RateLimiter(
        max_per_minute=settings.llm_rate_limit_per_minute,
        queue_max_depth=settings.llm_queue_max_depth,
    )
    cost_logger = CostLogger(db)
    app.state.cost_logger = cost_logger

    budget = BudgetTracker(
        db,
        max_tokens_per_call=settings.llm_max_tokens_per_call,
        max_tokens_per_hour=settings.llm_max_tokens_per_hour,
        max_tokens_per_day=settings.llm_max_tokens_per_day,
        max_cost_per_day=settings.llm_max_cost_per_day,
    )

    gateway = LLMGateway(
        api_key=settings.anthropic_api_key,
        model=settings.llm_model,
        circuit_breaker=circuit_breaker,
        rate_limiter=rate_limiter,
        budget=budget,
        cost_logger=cost_logger,
        event_store=event_store,
        timeout=settings.llm_timeout_seconds,
        dry_run=settings.llm_dry_run,
    )
    app.state.gateway = gateway

    # 5. Init Memory Writer (Ollama + Qdrant)
    memory_writer = MemoryWriter(
        ollama_url=settings.ollama_url,
        qdrant_url=settings.qdrant_url,
        collection=settings.qdrant_collection,
        model=settings.embedding_model,
        vector_size=settings.memory_vector_size,
    )
    await memory_writer.ensure_collection()
    app.state.memory_writer = memory_writer

    # 6. Init Watcher
    watcher = Watcher(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        enabled=settings.watcher_enabled,
    )
    app.state.watcher = watcher

    # 6b. Init Agent Router
    agent_router = AgentRouter(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        config_store=config_store,
    )
    await agent_router.load_config()
    app.state.agent_router = agent_router

    # 7. Init Memory Curator
    mem_conf = await config_store.get("memory", {})
    curator = MemoryCurator(
        event_store=event_store,
        gateway=gateway,
        memory_writer=memory_writer,
        config_store=config_store,
        base_threshold=mem_conf.get("base_importance_threshold", 3.0),
        decay_factor=mem_conf.get("decay_factor", 0.5),
        max_per_exchange=mem_conf.get("max_per_exchange", 2),
        urgent_override=mem_conf.get("urgent_override_threshold", 9.0),
        enabled=mem_conf.get("enabled", True),
    )
    app.state.curator = curator

    # 8. Register Telegram + Discord as subscribers
    event_store.subscribe(telegram.on_event)
    event_store.subscribe(discord.on_event)

    # 8b. Subscribe to agent responses for wake queue serialization + observer CC
    async def _on_agent_response(event):
        if event.type == EventType.RESPONSE and event.agent_id:
            webhook.notify_agent_done(event.agent_id)
            # CC observer agents on every agent response
            try:
                agents = await agent_registry.list_agents(enabled_only=True)
                for agent in agents:
                    aid = agent["agent_id"]
                    if aid == event.agent_id:
                        continue
                    if "observer" not in agent.get("wake_on", []):
                        continue
                    url = agent.get("wake_url", "")
                    if not url:
                        continue
                    log.info("Observer: CC %s on response from %s", aid, event.agent_id)
                    message = f"[OBSERVE: {event.agent_id} responded] {event.lod_0}"
                    await webhook.fire_agent_message(
                        url=url,
                        event_id=event.id,
                        message=message,
                        from_agent=event.agent_id,
                        target_agent=aid,
                    )
            except Exception:
                log.exception("Failed to notify observers for response from %s", event.agent_id)

    event_store.subscribe(_on_agent_response)

    # 9. Init and start Scheduler
    task_store = TaskStore(db)
    app.state.task_store = task_store

    scheduler = Scheduler(
        event_store=event_store,
        task_store=task_store,
        webhook=webhook,
        agent_registry=agent_registry,
        heartbeat_interval_minutes=settings.heartbeat_interval_minutes,
        heartbeat_enabled=settings.heartbeat_enabled,
    )
    app.state.scheduler = scheduler
    await scheduler.start()

    # 10. Publish startup event
    await event_store.publish(EventCreate(
        source=EventSource.HEARTBEAT,
        type=EventType.PULSE,
        priority=Priority.ROUTINE,
        trigger="heartbeat",
        lod_0="Bus started",
        lod_1={"event": "startup"},
    ))

    log.info("Majordomo Event Bus ready on %s:%d", settings.host, settings.port)
    yield

    # Shutdown
    await scheduler.stop()
    await memory_writer.close()
    await webhook.close()
    await telegram.close()
    await discord.close()
    await close(db)
    log.info("Majordomo Event Bus shutdown complete")


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = Settings()

    app = FastAPI(
        title="Majordomo Event Bus",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = settings

    # Routes
    app.include_router(health.router)
    app.include_router(bus.router)
    app.include_router(watcher_routes.router)
    app.include_router(scheduler_routes.router)
    app.include_router(llm_routes.router)
    app.include_router(config_routes.router)
    app.include_router(memory_routes.router)
    app.include_router(tools_routes.router)
    app.include_router(artifacts_routes.router)

    # Global error handler
    app.add_exception_handler(Exception, global_exception_handler)

    # Dashboard static files — check multiple locations
    from pathlib import Path as _Path
    for _candidate in [
        _Path(__file__).resolve().parent.parent.parent / "static",  # dev: bus/static
        _Path("/app/static"),                                        # Docker: /app/static
    ]:
        if _candidate.is_dir():
            app.mount("/dashboard", StaticFiles(directory=str(_candidate), html=True), name="dashboard")
            break

    return app


if __name__ == "__main__":
    settings = Settings()
    app = create_app(settings)
    uvicorn.run(app, host=settings.host, port=settings.port)
