"""Vehicle-service persistence models (own database ``vehicle_db``).

Phase 1 adds configuration revisions (editable drafts) and configuration snapshots
(immutable, hashed freezes). A snapshot stores a ``bom_revision_id`` reference only; the
BOM itself is owned by the inventory service (no cross-service foreign key).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from aerotrace_shared.db import (
    Base,
    JsonType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

VEHICLE_STATUSES = ("ACTIVE", "MAINTENANCE", "GROUNDED", "RETIRED")
CONFIGURATION_STATUSES = ("DRAFT", "FROZEN", "SUPERSEDED")


class Vehicle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A UAV airframe identified by a unique serial number."""

    __tablename__ = "vehicles"

    serial_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    firmware_version: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class ConfigurationRevision(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An editable, versioned vehicle configuration. Only one DRAFT/current per vehicle is typical."""

    __tablename__ = "configuration_revisions"
    __table_args__ = (
        UniqueConstraint("vehicle_id", "revision_number", name="uq_configuration_revision_number"),
    )

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    revision_number: Mapped[int] = mapped_column(nullable=False)
    firmware_version: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    autopilot_config: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict)
    payload_config: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict)
    bom_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", index=True)
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class ConfigurationSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable, hashed freeze of a configuration revision. Never updated or deleted."""

    __tablename__ = "configuration_snapshots"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    configuration_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("configuration_revisions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    revision_number: Mapped[int] = mapped_column(nullable=False)
    firmware_version: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    autopilot_config: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict)
    payload_config: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict)
    bom_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    snapshot_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


__all__ = [
    "CONFIGURATION_STATUSES",
    "VEHICLE_STATUSES",
    "ConfigurationRevision",
    "ConfigurationSnapshot",
    "Vehicle",
]