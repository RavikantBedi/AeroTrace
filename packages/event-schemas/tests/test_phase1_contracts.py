"""Phase 1 event-contract tests: configuration and inventory events are registered."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from aerotrace_events import Domain, get_event_spec, new_event, parse_payload, specs_for_domain


def test_inventory_events_registered() -> None:
    inventory_events = {spec.event_type for spec in specs_for_domain(Domain.INVENTORY)}
    assert {
        "supplier.created",
        "part_number.created",
        "lot.created",
        "part.created",
        "part.installed",
        "part.removed",
        "bom.revision.created",
        "bom.revision.released",
    } <= inventory_events


def test_configuration_events_are_vehicle_domain() -> None:
    assert get_event_spec("configuration.revision.created").domain is Domain.VEHICLE  # type: ignore[union-attr]
    assert get_event_spec("configuration.snapshot.created").domain is Domain.VEHICLE  # type: ignore[union-attr]


def test_snapshot_payload_roundtrip() -> None:
    now = datetime.now(UTC).isoformat()
    envelope = new_event(
        event_type="configuration.snapshot.created",
        producer="vehicle",
        payload={
            "snapshot_id": str(uuid.uuid4()),
            "configuration_id": str(uuid.uuid4()),
            "vehicle_id": str(uuid.uuid4()),
            "revision_number": 1,
            "snapshot_hash": "a" * 64,
            "bom_revision_id": str(uuid.uuid4()),
            "created_by": None,
            "created_at": now,
        },
    )
    parsed = parse_payload(envelope).model_dump()
    assert parsed["revision_number"] == 1
    assert len(parsed["snapshot_hash"]) == 64


def test_part_installed_payload_roundtrip() -> None:
    envelope = new_event(
        event_type="part.installed",
        producer="inventory",
        payload={
            "part_id": str(uuid.uuid4()),
            "vehicle_id": str(uuid.uuid4()),
            "installation_id": str(uuid.uuid4()),
            "installed_by": None,
            "installed_at": datetime.now(UTC).isoformat(),
        },
    )
    assert parse_payload(envelope).model_dump()["part_id"]


def test_part_installed_rejects_missing_fields() -> None:
    envelope = new_event(event_type="part.installed", producer="inventory", payload={"part_id": "x"})
    with pytest.raises(Exception):  # noqa: B017 - pydantic ValidationError
        parse_payload(envelope)