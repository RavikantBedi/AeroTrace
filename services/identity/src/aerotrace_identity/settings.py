"""Identity-service settings."""

from __future__ import annotations

from pydantic import AliasChoices, Field

from aerotrace_shared.config import ServiceSettings


class IdentitySettings(ServiceSettings):
    """Settings for the identity service; binds the identity database URL."""

    service_name: str = "identity"
    service_version: str = "0.1.0"
    database_url: str = Field(
        default="",
        validation_alias=AliasChoices("IDENTITY_DATABASE_URL", "DATABASE_URL"),
    )
