"""Vehicle-service settings."""

from __future__ import annotations

from pydantic import AliasChoices, Field

from aerotrace_shared.config import ServiceSettings


class VehicleSettings(ServiceSettings):
    """Settings for the vehicle service; binds the vehicle database URL."""

    service_name: str = "vehicle"
    service_version: str = "0.1.0"
    database_url: str = Field(
        default="",
        validation_alias=AliasChoices("VEHICLE_DATABASE_URL", "DATABASE_URL"),
    )
