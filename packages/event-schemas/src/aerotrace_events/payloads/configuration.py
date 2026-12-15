"""Payload models for vehicle-configuration events (Phase 1).

Configuration *revisions* are editable; a *snapshot* is the immutable, hashed freeze of a
revision that a flight references (Phase 2). The vendor owns the configuration; the BOM
revision is referenced by id only (no cross-service foreign key).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _ConfigurationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConfigurationRevisionCreatedPayloadV1(_ConfigurationPayload):
    configuration_id: uuid.UUID
    vehicle_id: uuid.UUID
    revision_number: int = Field(ge=1)
    firmware_version: str = Field(min_length=1, max_length=40)
    bom_revision_id: uuid.UUID | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime


class ConfigurationRevisionUpdatedPayloadV1(_ConfigurationPayload):
    configuration_id: uuid.UUID
    vehicle_id: uuid.UUID
    updated_by: uuid.UUID | None = None
    updated_at: datetime


class ConfigurationSnapshotCreatedPayloadV1(_ConfigurationPayload):
    snapshot_id: uuid.UUID
    configuration_id: uuid.UUID
    vehicle_id: uuid.UUID
    revision_number: int = Field(ge=1)
    snapshot_hash: str = Field(min_length=8, max_length=128)
    bom_revision_id: uuid.UUID | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime