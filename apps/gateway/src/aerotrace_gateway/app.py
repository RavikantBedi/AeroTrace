"""API gateway application factory."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.responses import Response

from aerotrace_shared.errors import (
    ForbiddenError,
    NotFoundError,
    build_error_body,
    register_exception_handlers,
)
from aerotrace_shared.health import ReadinessCheck, install_health
from aerotrace_shared.logging import configure_logging, get_logger
from aerotrace_shared.observability import install_observability
from aerotrace_shared.security import TokenAuthenticator, get_current_claims

from . import policy
from .proxy import forward
from .ratelimit import RateLimiter
from .settings import GatewaySettings

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}

_PROXY_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def create_app() -> FastAPI:
    """Build the gateway FastAPI application."""
    settings = GatewaySettings()
    configure_logging(settings)
    logger = get_logger("gateway")

    authenticator = TokenAuthenticator(
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        jwks_url=settings.gateway_jwks_url,
        jwks_ttl_seconds=settings.gateway_jwks_cache_ttl_seconds,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.http_client = httpx.AsyncClient(
            timeout=settings.gateway_http_timeout_seconds
        )
        redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
        app.state.redis = redis_client
        app.state.rate_limiter = RateLimiter(
            redis_client, per_minute=settings.rate_limit_per_minute, fail_closed=settings.is_production
        )
        try:
            await redis_client.ping()
        except Exception:
            logger.warning("Redis unavailable at startup", exc_info=True)
        logger.info("gateway started")
        try:
            yield
        finally:
            await app.state.http_client.aclose()
            await redis_client.aclose()  # type: ignore[attr-defined]  # present at runtime (redis>=5)
            logger.info("gateway stopped")

    app = FastAPI(
        title="AeroTrace API Gateway",
        version="0.1.0",
        description="Public API entry point: authN, RBAC, rate limiting, routing.",
        docs_url="/api/v1/docs",
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.authenticator = authenticator

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _request_size_limit(request: Request, call_next: Any) -> Response:
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit():
            if int(content_length) > settings.request_max_bytes:
                return JSONResponse(
                    status_code=413,
                    content=build_error_body("PAYLOAD_TOO_LARGE", "Request body is too large"),
                )
        return await call_next(request)

    @app.middleware("http")
    async def _security_headers(request: Request, call_next: Any) -> Response:
        response = await call_next(request)
        for header, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response

    register_exception_handlers(app)

    async def _redis_ready() -> bool:
        try:
            await app.state.redis.ping()
            return True
        except Exception:
            return False

    readiness: dict[str, ReadinessCheck] = {"redis": _redis_ready}
    install_health(app, settings, checks=readiness)
    install_observability(app, settings)

    @app.get("/api/v1/system/health", tags=["system"])
    async def system_health(request: Request) -> dict[str, Any]:
        client: httpx.AsyncClient = request.app.state.http_client
        targets = {
            "identity": settings.identity_service_url,
            "vehicle": settings.vehicle_service_url,
            "inventory": settings.inventory_service_url,
            "operations": settings.operations_service_url,
            "audit": settings.audit_service_url,
        }
        async def readiness_status(base_url: str) -> str:
            try:
                response = await client.get(f"{base_url.rstrip('/')}/readyz", timeout=3.0)
                return "ok" if response.status_code == 200 else "degraded"
            except httpx.HTTPError:
                return "unreachable"

        statuses = await asyncio.gather(*(readiness_status(url) for url in targets.values()))
        services = dict(zip(targets, statuses, strict=True))
        overall = "ok" if all(value == "ok" for value in services.values()) else "degraded"
        return {"status": overall, "services": services}

    @app.get("/api/v1/system/info", tags=["system"])
    async def system_info() -> dict[str, Any]:
        return settings.public_dict()

    @app.api_route("/{full_path:path}", methods=_PROXY_METHODS)
    async def proxy(request: Request, full_path: str) -> Response:
        path = "/" + full_path if full_path else "/"

        claims = None
        if not policy.is_anonymous(request.method, path):
            claims = await get_current_claims(request)
            permission = policy.required_permission(request.method, path)
            if (
                permission is not None
                and "*" not in claims.permissions
                and permission not in claims.permissions
            ):
                raise ForbiddenError("Insufficient permission for this operation")

        identity = claims.sub if claims is not None else (
            request.client.host if request.client else "anonymous"
        )
        await request.app.state.rate_limiter.check(identity)

        base_url = policy.upstream_for(settings, path)
        if base_url is None:
            raise NotFoundError("No route for this path")
        return await forward(request, base_url, path)

    return app
