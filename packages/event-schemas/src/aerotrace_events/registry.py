"""Event type registry: the single source of truth for which payload is valid.

Consumers only act on registered ``(event_type, event_version)`` pairs. An unknown or
unsupported pair is routed to the dead-letter topic instead of being guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .envelope import EventEnvelope
from .payloads import (
    AuditEventRecordedPayloadV1,
    BomLineAddedPayloadV1,
    BomRevisionCreatedPayloadV1,
    BomRevisionReleasedPayloadV1,
    ConfigurationRevisionCreatedPayloadV1,
    ConfigurationRevisionUpdatedPayloadV1,
    ConfigurationSnapshotCreatedPayloadV1,
    LotCreatedPayloadV1,
    PartCreatedPayloadV1,
    PartInstalledPayloadV1,
    PartNumberCreatedPayloadV1,
    PartRemovedPayloadV1,
    SupplierCreatedPayloadV1,
    UserCreatedPayloadV1,
    UserLoginFailedPayloadV1,
    UserLoginSucceededPayloadV1,
    UserRoleChangedPayloadV1,
    VehicleCreatedPayloadV1,
    VehicleUpdatedPayloadV1,
)
from .topics import Domain


class UnknownEventTypeError(LookupError):
    """Raised when an event type/version pair is not registered."""

    def __init__(self, event_type: str, event_version: int) -> None:
        super().__init__(f"unregistered event type {event_type!r} version {event_version}")
        self.event_type = event_type
        self.event_version = event_version


@dataclass(frozen=True, slots=True)
class EventTypeSpec:
    """Metadata for one versioned event type."""

    event_type: str
    event_version: int
    domain: Domain
    payload_model: type[BaseModel]
    description: str

    def payload_json_schema(self) -> dict[str, Any]:
        return self.payload_model.model_json_schema()


_SPECS: tuple[EventTypeSpec, ...] = (
    EventTypeSpec(
        event_type="identity.user.created",
        event_version=1,
        domain=Domain.IDENTITY,
        payload_model=UserCreatedPayloadV1,
        description="A user account was created by an administrator or bootstrap.",
    ),
    EventTypeSpec(
        event_type="identity.user.login_succeeded",
        event_version=1,
        domain=Domain.IDENTITY,
        payload_model=UserLoginSucceededPayloadV1,
        description="A user authenticated successfully.",
    ),
    EventTypeSpec(
        event_type="identity.user.login_failed",
        event_version=1,
        domain=Domain.IDENTITY,
        payload_model=UserLoginFailedPayloadV1,
        description="An authentication attempt failed (security evidence).",
    ),
    EventTypeSpec(
        event_type="identity.user.role_changed",
        event_version=1,
        domain=Domain.IDENTITY,
        payload_model=UserRoleChangedPayloadV1,
        description="A user's role changed (privilege change is audited).",
    ),
    EventTypeSpec(
        event_type="vehicle.created",
        event_version=1,
        domain=Domain.VEHICLE,
        payload_model=VehicleCreatedPayloadV1,
        description="A vehicle (airframe serial) was registered in the platform.",
    ),
    EventTypeSpec(
        event_type="vehicle.updated",
        event_version=1,
        domain=Domain.VEHICLE,
        payload_model=VehicleUpdatedPayloadV1,
        description="Vehicle master data changed; carries before/after evidence.",
    ),
    EventTypeSpec(
        event_type="audit.event.recorded",
        event_version=1,
        domain=Domain.AUDIT,
        payload_model=AuditEventRecordedPayloadV1,
        description="The audit service durably recorded an auditable fact.",
    ),
    # --- Phase 1: vehicle configuration (vehicle domain) ---
    EventTypeSpec(
        event_type="configuration.revision.created",
        event_version=1,
        domain=Domain.VEHICLE,
        payload_model=ConfigurationRevisionCreatedPayloadV1,
        description="A configuration revision was created for a vehicle.",
    ),
    EventTypeSpec(
        event_type="configuration.revision.updated",
        event_version=1,
        domain=Domain.VEHICLE,
        payload_model=ConfigurationRevisionUpdatedPayloadV1,
        description="A draft configuration was edited.",
    ),
    EventTypeSpec(
        event_type="configuration.snapshot.created",
        event_version=1,
        domain=Domain.VEHICLE,
        payload_model=ConfigurationSnapshotCreatedPayloadV1,
        description="A configuration revision was frozen into an immutable, hashed snapshot.",
    ),
    # --- Phase 1: inventory / part genealogy (inventory domain) ---
    EventTypeSpec(
        event_type="supplier.created",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=SupplierCreatedPayloadV1,
        description="A supplier was registered.",
    ),
    EventTypeSpec(
        event_type="part_number.created",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=PartNumberCreatedPayloadV1,
        description="A part number (catalog item) was created.",
    ),
    EventTypeSpec(
        event_type="lot.created",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=LotCreatedPayloadV1,
        description="A part lot was created for a part number and supplier.",
    ),
    EventTypeSpec(
        event_type="part.created",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=PartCreatedPayloadV1,
        description="A serialized part instance was created.",
    ),
    EventTypeSpec(
        event_type="part.installed",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=PartInstalledPayloadV1,
        description="A part was installed on a vehicle (genealogy edge opened).",
    ),
    EventTypeSpec(
        event_type="part.removed",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=PartRemovedPayloadV1,
        description="A part was removed from a vehicle (genealogy edge closed).",
    ),
    EventTypeSpec(
        event_type="bom.line.added",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=BomLineAddedPayloadV1,
        description="A draft bom_revision was edited.",
    ),
    EventTypeSpec(
        event_type="bom.revision.created",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=BomRevisionCreatedPayloadV1,
        description="A BOM revision was created for an assembly part number.",
    ),
    EventTypeSpec(
        event_type="bom.revision.released",
        event_version=1,
        domain=Domain.INVENTORY,
        payload_model=BomRevisionReleasedPayloadV1,
        description="A BOM revision was validated and released (immutable for use).",
    ),
)

class EngineeringChange(BaseModel):
    """Stable resource identity, monotonic revision and a bounded read projection."""

    model_config = ConfigDict(extra="forbid")
    resource_id: str = Field(min_length=1, max_length=64)
    kind: str = Field(min_length=1, max_length=48)
    revision: int = Field(ge=1)
    updated_by: str
    data: dict[str, Any]


ENGINEERING_EVENTS = {
    Domain.TEST: ("campaign.created", "plan.created", "case.created", "run.completed", "run.approved"),
    Domain.FLIGHT: ("created", "checklist.recorded"),
    Domain.TELEMETRY: ("log.uploaded", "log.validated", "log.parsing", "log.parsed", "log.failed"),
    Domain.ANALYTICS: ("analysis.completed", "anomaly.detected"),
    Domain.REPORT: ("requested", "generated", "failed"),
    Domain.ISSUE: ("created", "transitioned", "action.created", "verified"),
    Domain.PRODUCTION: ("order.created", "order.updated", "inspection.recorded"),
    Domain.SIMULATOR: ("run.completed", "regression.detected"),
    Domain.AI: ("document.indexed", "question.answered"),
}

_SPECS += tuple(
    EventTypeSpec(f"{domain.value}.{action}", 1, domain, EngineeringChange, action)
    for domain, actions in ENGINEERING_EVENTS.items()
    for action in actions
)

EVENT_TYPES: dict[tuple[str, int], EventTypeSpec] = {
    (spec.event_type, spec.event_version): spec for spec in _SPECS
}


def get_event_spec(event_type: str, event_version: int = 1) -> EventTypeSpec | None:
    """Return the registered spec, or ``None`` when the pair is unknown."""
    return EVENT_TYPES.get((event_type, event_version))


def specs_for_domain(domain: Domain) -> list[EventTypeSpec]:
    """Return every registered event type for a domain, ordered by name."""
    return sorted(
        (spec for spec in _SPECS if spec.domain is domain),
        key=lambda spec: (spec.event_type, spec.event_version),
    )


def parse_payload(envelope: EventEnvelope) -> BaseModel:
    """Validate an envelope payload against its registered model.

    Raises:
        UnknownEventTypeError: the pair is not registered.
        pydantic.ValidationError: the payload does not match the contract.
    """
    spec = get_event_spec(envelope.event_type, envelope.event_version)
    if spec is None:
        raise UnknownEventTypeError(envelope.event_type, envelope.event_version)
    return spec.payload_model.model_validate(envelope.payload)
