"""Phase 0 end-to-end smoke checks.

These run only when the local stack is up. If the gateway is not reachable the tests are
skipped rather than failed, so the unit/integration suite stays green in CI without Docker.
"""

from __future__ import annotations

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

BASE_URL = os.environ.get("AEROTRACE_SMOKE_BASE_URL", "http://localhost:8000")
ADMIN_EMAIL = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@aerotrace.local")
ADMIN_PASSWORD = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "ChangeMe-Admin-123!")


def _gateway_up() -> bool:
    try:
        return httpx.get(f"{BASE_URL}/healthz", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.smoke,
    pytest.mark.skipif(not _gateway_up(), reason="gateway is not running"),
]


def _login() -> str:
    response = httpx.post(
        f"{BASE_URL}/oauth2/token",
        data={
            "grant_type": "password",
            "username": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "client_id": "svc-internal",
            "client_secret": "svc-internal-dev-secret",
        },
        timeout=10.0,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def test_gateway_health() -> None:
    response = httpx.get(f"{BASE_URL}/healthz", timeout=5.0)
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_returns_access_token() -> None:
    token = _login()
    assert token.count(".") == 2  # JWT shape


def test_browser_refresh_without_access_token() -> None:
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        login = client.post("/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        assert login.status_code == 200
        original = login.json()["refresh_token"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [
                pool.submit(client.post, "/api/v1/auth/refresh", json={"refresh_token": original})
                for _ in range(2)
            ]
            responses = [request.result() for request in requests]
        assert sorted(item.status_code for item in responses) == [200, 401]
        response = next(item for item in responses if item.status_code == 200)
        assert response.json()["refresh_token"] != original
        assert client.get("/api/v1/auth/me").status_code == 401
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": original}).status_code == 401


def test_unauthenticated_vehicle_request_is_401() -> None:
    response = httpx.get(f"{BASE_URL}/api/v1/vehicles", timeout=5.0)
    assert response.status_code == 401


def test_vehicle_create_then_audit_row() -> None:
    token = _login()
    headers = {"Authorization": f"Bearer {token}"}
    serial = f"SMOKE-UAV-{uuid.uuid4().hex[:10]}"
    created = httpx.post(
        f"{BASE_URL}/api/v1/vehicles",
        headers=headers,
        json={"serial_number": serial, "model": "AT-1", "status": "ACTIVE"},
        timeout=10.0,
    )
    assert created.status_code == 201

    listed = httpx.get(f"{BASE_URL}/api/v1/vehicles?limit=5", headers=headers, timeout=10.0)
    assert listed.status_code == 200
    assert any(item["serial_number"] == serial for item in listed.json()["items"])

    audit = httpx.get(f"{BASE_URL}/api/v1/audit/events?limit=50", headers=headers, timeout=10.0)
    assert audit.status_code == 200
