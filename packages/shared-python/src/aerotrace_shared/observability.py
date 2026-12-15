"""OpenTelemetry tracing and Prometheus metrics.

Design: each service exports OTLP traces to the collector and exposes Prometheus
metrics on ``/metrics``. Tracing failures must never break the service, so every
instrumentation step is guarded.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import (
    DEPLOYMENT_ENVIRONMENT,
    SERVICE_NAME,
    SERVICE_NAMESPACE,
    SERVICE_VERSION,
    Resource,
)
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON, ParentBased, Sampler, TraceIdRatioBased
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from .config import ServiceSettings
from .logging import get_logger

logger = get_logger(__name__)

# ----- platform metrics (single registry per process) -----
HTTP_REQUESTS_TOTAL = Counter(
    "aerotrace_http_requests_total",
    "HTTP requests processed, by service, route template and status code.",
    ["service", "method", "route", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "aerotrace_http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["service", "method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
EVENTS_PUBLISHED_TOTAL = Counter(
    "aerotrace_events_published_total",
    "Domain events published to the broker.",
    ["service", "event_type"],
)
EVENTS_CONSUMED_TOTAL = Counter(
    "aerotrace_events_consumed_total",
    "Domain events consumed, by outcome.",
    ["service", "event_type", "result"],
)
EVENTS_DLQ_TOTAL = Counter(
    "aerotrace_events_dlq_total",
    "Events routed to a dead-letter topic.",
    ["service", "event_type"],
)
OUTBOX_PUBLISHED_TOTAL = Counter(
    "aerotrace_outbox_published_total",
    "Outbox rows successfully published.",
    ["event_type"],
)
OUTBOX_FAILED_TOTAL = Counter(
    "aerotrace_outbox_failed_total",
    "Outbox rows permanently failed.",
    ["event_type"],
)
OUTBOX_PENDING = Gauge(
    "aerotrace_outbox_pending",
    "Outbox rows waiting for publication.",
    ["service"],
)
KAFKA_CONSUMER_LAG = Gauge(
    "aerotrace_kafka_consumer_lag",
    "Consumer lag (highwatermark - position) per topic partition.",
    ["service", "topic", "partition"],
)
SERVICE_INFO = Gauge(
    "aerotrace_service_info",
    "Static service build/runtime information.",
    ["service", "version", "environment"],
)
READINESS_STATUS = Gauge(
    "aerotrace_service_ready",
    "1 when the service reports ready, 0 otherwise.",
    ["service"],
)


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record request counts and latency using the route template, not raw paths."""

    def __init__(self, app: Any, service_name: str) -> None:
        super().__init__(app)
        self.service_name = service_name

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            route_path = getattr(route, "path", None) or "unmatched"
            elapsed = time.perf_counter() - started
            HTTP_REQUESTS_TOTAL.labels(
                self.service_name, request.method, route_path, str(status_code)
            ).inc()
            HTTP_REQUEST_DURATION.labels(self.service_name, request.method, route_path).observe(elapsed)


def install_metrics(app: FastAPI, settings: ServiceSettings) -> None:
    """Expose Prometheus metrics at the configured path.

    Registered as an explicit route (not a mount) so an application catch-all route
    cannot shadow it and scrapes return 200 directly instead of a 307 redirect.
    """
    SERVICE_INFO.labels(settings.service_name, settings.service_version, settings.app_env).set(1)
    path = settings.prometheus_metrics_path if settings.prometheus_metrics_path.startswith("/") else "/metrics"

    @app.get(path, include_in_schema=False)
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


def add_correlation_middleware(app: FastAPI, *, service_name: str) -> None:
    """Propagate ``x-request-id``/``x-correlation-id`` and bind logging context.

    IDs are taken from the inbound headers when present (so a gateway request keeps one
    identity across hops) and generated otherwise.
    """
    from .logging import correlation_id_var, request_id_var

    @app.middleware("http")
    async def _correlation_middleware(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        correlation_id = request.headers.get("x-correlation-id") or request_id

        rid_token = request_id_var.set(request_id)
        cid_token = correlation_id_var.set(correlation_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(rid_token)
            correlation_id_var.reset(cid_token)

        response.headers["x-request-id"] = request_id
        response.headers["x-correlation-id"] = correlation_id
        response.headers["x-service"] = service_name
        return response


def install_observability(
    app: FastAPI,
    settings: ServiceSettings,
    *,
    engine: Any = None,
    redis_client: Any = None,
) -> TracerProvider | None:
    """Install metrics, correlation middleware and tracing in one call."""
    app.add_middleware(MetricsMiddleware, service_name=settings.service_name)
    add_correlation_middleware(app, service_name=settings.service_name)
    install_metrics(app, settings)
    return setup_tracing(app, settings, engine=engine, redis_client=redis_client)


def setup_tracing(
    app: FastAPI,
    settings: ServiceSettings,
    *,
    engine: Any = None,
    redis_client: Any = None,
) -> TracerProvider | None:
    """Configure OTLP tracing plus automatic instrumentation. Returns the provider."""
    if settings.otel_sdk_disabled:
        logger.info("tracing disabled by configuration")
        return None

    try:
        resource = Resource.create(
            {
                SERVICE_NAME: settings.service_name,
                SERVICE_VERSION: settings.service_version,
                SERVICE_NAMESPACE: settings.otel_service_namespace,
                DEPLOYMENT_ENVIRONMENT: settings.app_env,
            }
        )
        sampler: Sampler = (
            ALWAYS_ON
            if settings.otel_traces_sampler == "always_on"
            else ParentBased(TraceIdRatioBased(settings.otel_traces_sampler_arg))
        )

        provider = TracerProvider(resource=resource, sampler=sampler)
        exporter = OTLPSpanExporter(
            endpoint=settings.otel_exporter_otlp_endpoint,
            insecure=settings.otel_exporter_otlp_endpoint.startswith("http://"),
            timeout=5,
        )
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(
            app,
            tracer_provider=provider,
            excluded_urls="healthz,readyz,metrics",
        )

        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument(tracer_provider=provider)

        if engine is not None:
            from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

            SQLAlchemyInstrumentor().instrument(
                engine=engine.sync_engine, tracer_provider=provider
            )
        if redis_client is not None:
            from opentelemetry.instrumentation.redis import RedisInstrumentor

            RedisInstrumentor().instrument(tracer_provider=provider)

        logger.info(
            "tracing configured",
            extra={"otlp_endpoint": settings.otel_exporter_otlp_endpoint},
        )
        return provider
    except Exception:  # pragma: no cover - observability must not stop the service
        logger.exception("failed to configure tracing; continuing without telemetry")
        return None


def shutdown_tracing(provider: TracerProvider | None) -> None:
    """Flush pending spans on shutdown."""
    if provider is None:
        return
    try:
        provider.shutdown()
    except Exception:  # pragma: no cover
        logger.warning("tracing shutdown failed", exc_info=True)
