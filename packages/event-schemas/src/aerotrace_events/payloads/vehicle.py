"""Payload models for vehicle-domain events (Phase 0)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _VehiclePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VehicleCreatedPayloadV1(_VehiclePayload):
    vehicle_id: uuid.UUID
    serial_number: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=80)
    firmware_version: str = Field(min_length=1, max_length=40)
    status: str = Field(min_length=1, max_length=32)
    created_by: uuid.UUID | None = None
    created_at: datetime


class VehicleUpdatedPayloadV1(_VehiclePayload):
    vehicle_id: uuid.UUID
    serial_number: str
    changed_fields: list[str] = Field(default_factory=list)
    status: str
    updated_by: uuid.UUID | None = None
    updated_at: datetime
    # Audit-grade before/after evidence for the changed fields only.
    before: dict[str, Any] = Field(default_factory=dict)
    after: dict[str, Any] = Field(default_factory=dict)
