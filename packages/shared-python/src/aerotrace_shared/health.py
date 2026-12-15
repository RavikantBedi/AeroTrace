"""Liveness and readiness endpoints shared by every service.

``/healthz`` answers "is the process up?" and never touches dependencies.
``/readyz`` runs the registered checks (database, broker, cache) and returns 503 when
any of them fail, so a misconfigured service is drained rather than serving errors.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .config import ServiceSettings
from .observability import READINESS_STATUS

ReadinessCheck = Callable[[], Awaitable[bool]]


def install_health(
    app: FastAPI,
    settings: ServiceSettings,
    *,
    checks: dict[str, ReadinessCheck] | None = None,
) -> None:
    """Register ``/healthz`` and ``/readyz`` on the application."""
    readiness_checks: dict[str, ReadinessCheck] = dict(checks or {})

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": settings.service_name,
            "version": settings.service_version,
        }

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> JSONResponse:
        results: dict[str, bool] = {}
        ready = True
        for name, check in readiness_checks.items():
            try:
                passed = await check()
            except Exception:
                passed = False
            results[name] = passed
            ready = ready and passed
        READINESS_STATUS.labels(settings.service_name).set(1 if ready else 0)
        body = {
            "status": "ready" if ready else "not_ready",
            "service": settings.service_name,
            "checks": results,
        }
        return JSONResponse(status_code=200 if ready else 503, content=body)
