"""Error-envelope tests."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from aerotrace_shared.errors import ForbiddenError, register_exception_handlers


def _app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/forbidden")
    def forbidden() -> None:
        raise ForbiddenError("nope")

    @app.get("/missing")
    def missing() -> None:
        raise HTTPException(status_code=404, detail="missing")

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    return app


def test_domain_error_envelope() -> None:
    client = TestClient(_app(), raise_server_exceptions=False)
    response = client.get("/forbidden")
    assert response.status_code == 403
    body = response.json()
    assert body["error"]["code"] == "FORBIDDEN"
    assert "request_id" in body["error"]


def test_http_exception_mapped_to_envelope() -> None:
    client = TestClient(_app(), raise_server_exceptions=False)
    response = client.get("/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_unhandled_exception_is_internal() -> None:
    client = TestClient(_app(), raise_server_exceptions=False)
    response = client.get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"
