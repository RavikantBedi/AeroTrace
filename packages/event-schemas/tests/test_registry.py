"""Event registry tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from aerotrace_events import (
    Domain,
    UnknownEventTypeError,
    get_event_spec,
    new_event,
    parse_payload,
    specs_for_domain,
)


def test_known_spec() -> None:
    spec = get_event_spec("vehicle.created")
    assert spec is not None
    assert spec.domain is Domain.VEHICLE


def test_unknown_spec_is_none() -> None:
    assert get_event_spec("does.not.exist") is None


def test_parse_payload_valid() -> None:
    envelope = new_event(
        event_type="vehicle.created",
        producer="vehicle",
        payload={
            "vehicle_id": str(uuid.uuid4()),
            "serial_number": "DEMO-UAV-001",
            "model": "AT-1",
            "firmware_version": "FW-1.4.2",
            "status": "ACTIVE",
            "created_by": None,
            "created_at": datetime.now(UTC).isoformat(),
        },
    )
    parsed = parse_payload(envelope)
    assert parsed.model_dump()["serial_number"] == "DEMO-UAV-001"


def test_parse_payload_rejects_unknown_type() -> None:
    envelope = new_event(event_type="vehicle.removed", producer="vehicle", payload={})
    with pytest.raises(UnknownEventTypeError):
        parse_payload(envelope)


def test_parse_payload_rejects_bad_shape() -> None:
    envelope = new_event(event_type="vehicle.created", producer="vehicle", payload={"nope": 1})
    with pytest.raises(ValidationError):
        parse_payload(envelope)


def test_specs_for_domain() -> None:
    specs = specs_for_domain(Domain.IDENTITY)
    assert {spec.event_type for spec in specs} >= {
        "identity.user.created",
        "identity.user.login_succeeded",
    }
