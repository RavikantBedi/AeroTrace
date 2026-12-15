"""Audit-service settings."""

from __future__ import annotations

from pydantic import AliasChoices, Field

from aerotrace_shared.config import ServiceSettings


class AuditSettings(ServiceSettings):
    """Settings for the audit service; binds the audit database URL."""

    service_name: str = "audit"
    service_version: str = "0.1.0"
    database_url: str = Field(
        default="",
        validation_alias=AliasChoices("AUDIT_DATABASE_URL", "DATABASE_URL"),
    )
