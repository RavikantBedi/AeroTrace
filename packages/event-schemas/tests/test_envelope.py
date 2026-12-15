"""Envelope contract tests."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import pytest

from aerotrace_events import EventEnvelope, new_event


def test_new_event_defaults() -> None:
    envelope = new_event(event_type="vehicle.created", producer="vehicle", payload={"a": 1})
    assert isinstance(envelope.event_id, uuid.UUID)
    assert envelope.event_version == 1
    assert envelope.payload == {"a": 1}
    assert envelope.timestamp.tzinfo is not None


def test_roundtrip_bytes() -> None:
    envelope = new_event(event_type="vehicle.created", producer="vehicle", payload={"x": "y"})
    restored = EventEnvelope.from_bytes(envelope.to_bytes())
    assert restored.event_id == envelope.event_id
    assert restored.event_type == envelope.event_type
    assert restored.payload == envelope.payload


def test_serialized_is_compact_and_sorted() -> None:
    envelope = new_event(event_type="vehicle.created", producer="vehicle", payload={"b": 1, "a": 2})
    raw = envelope.to_bytes().decode("utf-8")
    assert " " not in raw
    assert raw.index('"causation_id"') < raw.index('"event_id"')


def test_rejects_naive_timestamp() -> None:
    with pytest.raises(ValueError):
        EventEnvelope(
            event_type="vehicle.created",
            producer="vehicle",
            timestamp=datetime(2026, 1, 1),  # deliberately naive
        )


def test_rejects_bad_event_type() -> None:
    with pytest.raises(ValueError):
        new_event(event_type="VehicleCreated", producer="vehicle", payload={})


def test_extra_fields_forbidden() -> None:
    payload = json.loads(
        json.dumps(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": "vehicle.created",
                "producer": "vehicle",
                "timestamp": datetime.now(UTC).isoformat(),
                "payload": {},
                "unexpected": True,
            }
        )
    )
    with pytest.raises(ValueError):
        EventEnvelope.model_validate(payload)
