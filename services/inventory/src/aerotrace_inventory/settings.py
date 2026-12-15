"""Inventory-service settings."""

from __future__ import annotations

from pydantic import AliasChoices, Field

from aerotrace_shared.config import ServiceSettings


class InventorySettings(ServiceSettings):
    """Settings for the inventory service; binds the inventory database URL."""

    service_name: str = "inventory"
    service_version: str = "0.1.0"
    database_url: str = Field(
        default="",
        validation_alias=AliasChoices("INVENTORY_DATABASE_URL", "DATABASE_URL"),
    )