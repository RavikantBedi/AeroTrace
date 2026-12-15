"""Inventory-service persistence models (own database ``inventory_db``).

``vehicle_id`` on installations is an opaque reference to the vehicle service; there is
no cross-service foreign key (ADR-0005). Genealogy is reconstructed from the append-only
installation history.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from aerotrace_shared.db import Base, TimestampMixin, UUIDPrimaryKeyMixin

PART_STATUSES = ("IN_STOCK", "INSTALLED", "RETIRED", "SCRAPPED")
BOM_STATUSES = ("DRAFT", "RELEASED", "OBSOLETE")


class Supplier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "suppliers"

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class PartNumber(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "part_numbers"

    part_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="EA")
    created_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class Lot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "part_lots"
    __table_args__ = (UniqueConstraint("part_number_id", "lot_number", name="uq_lot_number"),)

    part_number_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("part_numbers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lot_number: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    manufactured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Part(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "parts"

    part_number_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("part_numbers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    serial_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("part_lots.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="IN_STOCK", index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class BomRevision(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bom_revisions"
    __table_args__ = (
        UniqueConstraint("assembly_part_number_id", "revision_code", name="uq_bom_revision_code"),
    )

    assembly_part_number_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("part_numbers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    revision_code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT", index=True)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BomLine(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bom_lines"
    __table_args__ = (UniqueConstraint("bom_revision_id", "position", name="uq_bom_line_position"),)

    bom_revision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bom_revisions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    part_number_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("part_numbers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    position: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_serialized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PartInstallation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only genealogy edge: a part installed on (and possibly removed from) a vehicle."""

    __tablename__ = "part_installations"
    __table_args__ = (
        Index(
            "uq_part_installations_active_part",
            "part_id",
            unique=True,
            postgresql_where=text("removed_at IS NULL"),
            sqlite_where=text("removed_at IS NULL"),
        ),
        Index("ix_part_installations_vehicle", "vehicle_id"),
    )

    part_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parts.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    installed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    installed_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    removed_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    notes: Mapped[str] = mapped_column(String(500), nullable=False, default="")


__all__ = [
    "BOM_STATUSES",
    "PART_STATUSES",
    "BomLine",
    "BomRevision",
    "Lot",
    "Part",
    "PartInstallation",
    "PartNumber",
    "Supplier",
]