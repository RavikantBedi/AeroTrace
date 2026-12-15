"""Local multi-domain host. Repositories and publishers use independent database pools."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from aerotrace_events import Domain, topic_for
from aerotrace_shared.db import ping_database
from aerotrace_shared.errors import NotFoundError, build_error_body, register_exception_handlers
from aerotrace_shared.health import install_health
from aerotrace_shared.kafka import EventConsumer, KafkaProducer
from aerotrace_shared.logging import configure_logging
from aerotrace_shared.observability import install_observability
from aerotrace_shared.outbox import OutboxPublisher
from aerotrace_shared.security import TokenAuthenticator

from . import analytics, evidence, flight, production, quality, reports, simulator, telemetry
from .store import Data, authorize, databases, db, initialize, settings
from .workers import worker

configure_logging(settings)
GROUPS = {
    "test-campaigns": ("test", ("campaign", "plan", "case", "run")),
    "flights": ("flight", ("flight",)),
    "telemetry": ("telemetry", ("log",)),
    "analytics": ("analytics", ("analysis", "anomaly")),
    "reports": ("report", ("report",)),
    "issues": ("issue", ("issue",)),
    "production": ("production", ("order", "inspection")),
    "simulator": ("simulator", ("simulation",)),
    "ai": ("ai", ("document", "answer")),
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    initialize()
    async with httpx.AsyncClient(timeout=8, trust_env=False) as http:
        app.state.http = http
        producer = KafkaProducer(settings)
        await producer.start()
        publishers = [
            OutboxPublisher(database.sessions, producer, database.settings) for database in databases.values()
        ]
        consumer = EventConsumer(
            settings,
            topics=[topic_for(Domain.TELEMETRY)],
            group_id=settings.consumer_group("analytics"),
            handler=analytics.consume,
            dlq_producer=producer,
        )
        app.state.consumer = consumer
        jobs: list[asyncio.Task[None]] = []
        app.state.jobs = jobs
        try:
            await consumer.start()
            for publisher in publishers:
                await publisher.start()
            jobs.extend(asyncio.create_task(worker(domain)) for domain in ("report", "telemetry"))
            yield
        finally:
            for task in jobs:
                task.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            await asyncio.gather(*(p.stop() for p in publishers))
            await consumer.stop()
            await producer.stop()
            await asyncio.gather(*(d.engine.dispose() for d in databases.values()))


app = FastAPI(title="AeroTrace engineering", lifespan=lifespan)
app.state.settings = settings
app.state.authenticator = TokenAuthenticator(
    issuer=settings.jwt_issuer, audience=settings.jwt_audience, jwks_url=settings.gateway_jwks_url
)
register_exception_handlers(app)


@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeoutError)
async def database_unavailable(_: Request, exc: Exception) -> JSONResponse:
    logging.getLogger("operations.database").warning("Database unavailable: %s", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content=build_error_body("SERVICE_UNAVAILABLE", "Database temporarily unavailable"),
        headers={"Retry-After": "2"},
    )


routes = APIRouter(prefix="/api/v1", dependencies=[Depends(authorize)])
for module in (flight, telemetry, analytics, reports, quality, production, simulator, evidence):
    routes.include_router(module.router)


@routes.get("/{group}")
async def browse(
    group: str,
    kind: str | None = None,
    parent: str | None = None,
    limit: int = Query(100, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[Data]:
    if group not in GROUPS:
        raise NotFoundError("Unknown resource")
    domain, kinds = GROUPS[group]
    if kind is not None and kind not in kinds:
        raise NotFoundError("Unknown record type")
    return await db(domain).list(kind or kinds[0], parent, limit, offset)


async def ready() -> bool:
    return (
        app.state.consumer.running
        and len(app.state.jobs) == 2
        and all(not t.done() for t in app.state.jobs)
        and all(await asyncio.gather(*(ping_database(d.engine) for d in databases.values())))
    )


app.include_router(routes)
install_health(app, settings, checks={"operations": ready})
install_observability(app, settings)
