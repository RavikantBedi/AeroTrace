"""Vehicle service application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from aerotrace_shared.db import Base, build_engine, build_session_factory, ping_database
from aerotrace_shared.errors import register_exception_handlers
from aerotrace_shared.health import ReadinessCheck, install_health
from aerotrace_shared.kafka import KafkaProducer
from aerotrace_shared.logging import configure_logging, get_logger
from aerotrace_shared.observability import install_observability
from aerotrace_shared.outbox import OutboxPublisher
from aerotrace_shared.security import TokenAuthenticator

from .api import config_router, router
from .service import ConfigurationService, VehicleService
from .settings import VehicleSettings


def create_app() -> FastAPI:
    """Build the vehicle FastAPI application."""
    settings = VehicleSettings()
    configure_logging(settings)
    logger = get_logger("vehicle")

    engine = build_engine(settings) if settings.database_url else None
    session_factory = build_session_factory(engine) if engine is not None else None
    vehicle_service = VehicleService(settings)
    configuration_service = ConfigurationService(settings)

    public_key_path = Path(settings.jwt_public_key_path)
    if public_key_path.is_file():
        authenticator = TokenAuthenticator(
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            public_key_pem=public_key_path.read_bytes(),
        )
    else:
        authenticator = TokenAuthenticator(
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            jwks_url=settings.gateway_jwks_url,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if engine is not None and settings.auto_create_schema:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)

        producer: KafkaProducer | None = None
        publisher: OutboxPublisher | None = None
        if settings.kafka_enabled and session_factory is not None:
            candidate = KafkaProducer(settings)
            try:
                await candidate.start()
                publisher = OutboxPublisher(session_factory, candidate, settings)
                await publisher.start()
                producer = candidate
            except Exception:
                logger.warning("event broker unavailable; outbox publishing disabled", exc_info=True)

        logger.info("vehicle service started")
        try:
            yield
        finally:
            if publisher is not None:
                await publisher.stop()
            if producer is not None:
                await producer.stop()
            if engine is not None:
                await engine.dispose()
            logger.info("vehicle service stopped")

    app = FastAPI(
        title="AeroTrace Vehicle Service",
        version="0.1.0",
        description="UAV vehicle registry with transactional outbox events.",
        docs_url="/api/v1/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.vehicle_service = vehicle_service
    app.state.configuration_service = configuration_service
    app.state.authenticator = authenticator

    register_exception_handlers(app)
    app.include_router(router)
    app.include_router(config_router)

    readiness: dict[str, ReadinessCheck] = {}
    if engine is not None:
        db_engine = engine

        async def _database_ready() -> bool:
            return await ping_database(db_engine)

        readiness["database"] = _database_ready
    install_health(app, settings, checks=readiness)
    install_observability(app, settings, engine=engine)

    return app
