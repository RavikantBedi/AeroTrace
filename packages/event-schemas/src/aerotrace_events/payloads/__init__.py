"""Registered payloads for versioned events."""

from __future__ import annotations

from .audit import AuditEventRecordedPayloadV1
from .configuration import (
    ConfigurationRevisionCreatedPayloadV1,
    ConfigurationRevisionUpdatedPayloadV1,
    ConfigurationSnapshotCreatedPayloadV1,
)
from .identity import (
    UserCreatedPayloadV1,
    UserLoginFailedPayloadV1,
    UserLoginSucceededPayloadV1,
    UserRoleChangedPayloadV1,
)
from .inventory import (
    BomLineAddedPayloadV1,
    BomRevisionCreatedPayloadV1,
    BomRevisionReleasedPayloadV1,
    LotCreatedPayloadV1,
    PartCreatedPayloadV1,
    PartInstalledPayloadV1,
    PartNumberCreatedPayloadV1,
    PartRemovedPayloadV1,
    SupplierCreatedPayloadV1,
)
from .vehicle import VehicleCreatedPayloadV1, VehicleUpdatedPayloadV1

__all__ = [
    "AuditEventRecordedPayloadV1",
    "BomLineAddedPayloadV1",
    "BomRevisionCreatedPayloadV1",
    "BomRevisionReleasedPayloadV1",
    "ConfigurationRevisionCreatedPayloadV1",
    "ConfigurationRevisionUpdatedPayloadV1",
    "ConfigurationSnapshotCreatedPayloadV1",
    "LotCreatedPayloadV1",
    "PartCreatedPayloadV1",
    "PartInstalledPayloadV1",
    "PartNumberCreatedPayloadV1",
    "PartRemovedPayloadV1",
    "SupplierCreatedPayloadV1",
    "UserCreatedPayloadV1",
    "UserLoginFailedPayloadV1",
    "UserLoginSucceededPayloadV1",
    "UserRoleChangedPayloadV1",
    "VehicleCreatedPayloadV1",
    "VehicleUpdatedPayloadV1",
]