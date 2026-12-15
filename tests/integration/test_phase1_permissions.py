"""Gateway permissions for Phase 1 read, validation and mutation routes."""

from aerotrace_gateway.policy import required_permission
from aerotrace_shared.security import permissions_for_roles


def test_phase1_role_boundaries() -> None:
    writes = {"vehicle:write", "part:write", "bom:write"}
    for role in ("VIEWER", "PILOT", "QUALITY", "MANAGER", "ANALYST"):
        allowed = permissions_for_roles([role])
        assert "vehicle:read" in allowed
        assert not any(item.endswith(":write") or item == "*" for item in allowed)
    for role in ("ENGINEER", "PRODUCTION"):
        assert writes <= set(permissions_for_roles([role]))
    assert permissions_for_roles(["ADMIN"]) == ["*"]


def test_validation_is_read_only_and_release_requires_write() -> None:
    base = "/api/v1/boms/123"
    assert required_permission("POST", base + "/validate") == "bom:read"
    assert required_permission("POST", base + "/release") == "bom:write"
    assert required_permission("POST", base + "/lines") == "bom:write"
    assert required_permission("POST", "/api/v1/inventory/install") == "part:write"
    assert required_permission("POST", "/api/v1/configurations/123/snapshot") == "vehicle:write"
