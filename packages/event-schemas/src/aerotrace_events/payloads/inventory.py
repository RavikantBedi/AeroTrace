"""Payload models for inventory / part-genealogy events (Phase 1).

Published on ``aerotrace.inventory.events.v1``. ``vehicle_id`` is an opaque reference to
the vehicle service (no cross-service foreign key); genealogy is joined in the read model.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _InventoryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SupplierCreatedPayloadV1(_InventoryPayload):
    supplier_id: uuid.UUID
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime


class PartNumberCreatedPayloadV1(_InventoryPayload):
    part_number_id: uuid.UUID
    part_number: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime


class LotCreatedPayloadV1(_InventoryPayload):
    lot_id: uuid.UUID
    part_number_id: uuid.UUID
    lot_number: str = Field(min_length=1, max_length=64)
    supplier_id: uuid.UUID | None = None
    created_at: datetime


class PartCreatedPayloadV1(_InventoryPayload):
    part_id: uuid.UUID
    part_number_id: uuid.UUID
    serial_number: str = Field(min_length=1, max_length=64)
    status: str = Field(min_length=1, max_length=32)
    lot_id: uuid.UUID | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime


class PartInstalledPayloadV1(_InventoryPayload):
    part_id: uuid.UUID
    vehicle_id: uuid.UUID
    installation_id: uuid.UUID
    installed_by: uuid.UUID | None = None
    installed_at: datetime


class PartRemovedPayloadV1(_InventoryPayload):
    part_id: uuid.UUID
    vehicle_id: uuid.UUID
    installation_id: uuid.UUID
    removed_by: uuid.UUID | None = None
    removed_at: datetime


class BomLineAddedPayloadV1(_InventoryPayload):
    bom_revision_id: uuid.UUID
    line_id: uuid.UUID
    part_number_id: uuid.UUID
    quantity: int = Field(ge=1, le=10000)
    created_by: uuid.UUID | None = None
    created_at: datetime


class BomRevisionCreatedPayloadV1(_InventoryPayload):
    bom_revision_id: uuid.UUID
    assembly_part_number_id: uuid.UUID
    revision_code: str = Field(min_length=1, max_length=40)
    status: str = Field(min_length=1, max_length=20)
    created_at: datetime


class BomRevisionReleasedPayloadV1(_InventoryPayload):
    bom_revision_id: uuid.UUID
    assembly_part_number_id: uuid.UUID
    revision_code: str = Field(min_length=1, max_length=40)
    line_count: int = Field(ge=0)
    released_at: datetime