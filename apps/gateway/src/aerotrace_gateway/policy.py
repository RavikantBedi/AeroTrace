"""Gateway authorization policy: which paths are anonymous and what each path requires.

The gateway enforces a coarse, method-aware permission per route prefix. Services still
enforce their own fine-grained checks, so a gateway bug cannot grant access (defence in
depth). Permissions are carried in the verified access token.
"""

from __future__ import annotations

from aerotrace_shared.config import ServiceSettings

# (method, exact-path or path-prefix)
_ANONYMOUS_EXACT: set[tuple[str, str]] = {
    ("POST", "/oauth2/token"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("GET", "/healthz"),
    ("GET", "/readyz"),
    ("GET", "/api/v1/system/health"),
}
_ANONYMOUS_PREFIX: tuple[str, ...] = (
    "/.well-known/",
)

_READ_METHODS = {"GET", "HEAD", "OPTIONS"}


def is_anonymous(method: str, path: str) -> bool:
    """True when the path may be called without a token."""
    if (method.upper(), path) in _ANONYMOUS_EXACT:
        return True
    return any(path.startswith(prefix) for prefix in _ANONYMOUS_PREFIX)


ENGINEERING_ROUTES = {
    "test-campaigns": "test", "flights": "flight", "telemetry": "telemetry",
    "analytics": "analytics", "reports": "report", "issues": "issue",
    "production": "production", "simulator": "simulator", "ai": "ai",
}


def engineering_domain(path: str) -> str | None:
    return ENGINEERING_ROUTES.get(path.removeprefix("/api/v1/").split("/")[0]) if path.startswith("/api/v1/") else None


def required_permission(method: str, path: str) -> str | None:
    """Return the permission a route requires, or ``None`` for "any authenticated user"."""
    write = method.upper() not in _READ_METHODS
    domain = engineering_domain(path)
    if domain:
        if not write or path == "/api/v1/ai/ask":
            return "engineering:read"
        if path.endswith("/approve"):
            return "engineering:approve"
        return f"{domain}:manage"
    if path.startswith("/api/v1/vehicles") or path.startswith("/api/v1/configurations"):
        return "vehicle:write" if write else "vehicle:read"
    if path.startswith("/api/v1/configuration-snapshots"):
        return "vehicle:read"
    if path.startswith(("/api/v1/inventory", "/api/v1/parts", "/api/v1/part-numbers", "/api/v1/lots")):
        return "part:write" if write else "part:read"
    if path.startswith("/api/v1/boms"):
        if method.upper() == "POST" and path.endswith("/validate") and path.count("/") == 5:
            return "bom:read"
        return "bom:write" if write else "bom:read"
    if path.startswith("/api/v1/suppliers"):
        return "supplier:write" if write else "supplier:read"
    if path.startswith("/api/v1/audit"):
        return "audit:read"
    if path.startswith("/api/v1/users") or path.startswith("/api/v1/roles"):
        return "identity:admin"
    return None


def upstream_for(settings: ServiceSettings, path: str) -> str | None:
    """Resolve the upstream service base URL for a path, or ``None`` if unroutable."""
    if engineering_domain(path):
        return settings.operations_service_url
    if path.startswith(("/api/v1/vehicles", "/api/v1/configurations", "/api/v1/configuration-snapshots")):
        return settings.vehicle_service_url
    if path.startswith(
        (
            "/api/v1/inventory",
            "/api/v1/parts",
            "/api/v1/part-numbers",
            "/api/v1/lots",
            "/api/v1/boms",
            "/api/v1/suppliers",
        )
    ):
        return settings.inventory_service_url
    if path.startswith("/api/v1/audit"):
        return settings.audit_service_url
    if path.startswith(
        ("/api/v1/auth", "/api/v1/users", "/api/v1/roles", "/oauth2", "/.well-known")
    ):
        return settings.identity_service_url
    return None
