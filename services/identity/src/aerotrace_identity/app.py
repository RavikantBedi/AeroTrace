"""Identity service application factory."""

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
from aerotrace_shared.security import TokenAuthenticator, public_jwk

from .api import router
from .service import AuthService
from .settings import IdentitySettings


def create_app() -> FastAPI:
    """Build the identity FastAPI application."""
    settings = IdentitySettings()
    configure_logging(settings)
    logger = get_logger("identity")

    engine = build_engine(settings) if settings.database_url else None
    session_factory = build_session_factory(engine) if engine is not None else None
    auth_service = AuthService(settings)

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
            jwks_url=f"{settings.jwt_issuer.rstrip('/')}/.well-known/jwks.json",
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if engine is not None and settings.auto_create_schema:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        if settings.bootstrap_enabled and session_factory is not None:
            async with session_factory() as session:
                await auth_service.bootstrap(session)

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

        logger.info("identity service started")
        try:
            yield
        finally:
            if publisher is not None:
                await publisher.stop()
            if producer is not None:
                await producer.stop()
            if engine is not None:
                await engine.dispose()
            logger.info("identity service stopped")

    app = FastAPI(
        title="AeroTrace Identity Service",
        version="0.1.0",
        description="OAuth2/OIDC, JWT issuance, JWKS and RBAC for AeroTrace.",
        docs_url="/api/v1/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        lifespan=lifespan,
    )

    private_key_path = Path(settings.jwt_private_key_path)
    jwks_document = (
        {"keys": [public_jwk(private_key_path.read_bytes(), settings.jwt_key_id)]}
        if private_key_path.is_file()
        else {"keys": []}
    )

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.auth_service = auth_service
    app.state.authenticator = authenticator
    app.state.jwks = jwks_document

    register_exception_handlers(app)
    app.include_router(router)

    readiness: dict[str, ReadinessCheck] = {}
    if engine is not None:
        db_engine = engine

        async def _database_ready() -> bool:
            return await ping_database(db_engine)

        readiness["database"] = _database_ready
    install_health(app, settings, checks=readiness)
    install_observability(app, settings, engine=engine)

    return app
