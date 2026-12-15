"""AeroTrace API Gateway.

Public entry point: token validation, per-route RBAC, Redis rate limiting, correlation
propagation, and reverse proxying to identity/vehicle/audit. No business logic, no
database access.
"""

from __future__ import annotations

__version__ = "0.1.0"

__all__ = ["__version__"]
