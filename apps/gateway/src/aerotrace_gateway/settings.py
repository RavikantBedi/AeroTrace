"""Gateway settings. The gateway has no database of its own."""

from __future__ import annotations

from aerotrace_shared.config import ServiceSettings


class GatewaySettings(ServiceSettings):
    """Settings for the API gateway."""

    service_name: str = "gateway"
    service_version: str = "0.1.0"
