"""Event envelope shared by every producer and consumer.

Envelope fields are mandated by the project specification (section 7):
``event_id, event_type, event_version, timestamp, producer, correlation_id,
causation_id, payload``.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

EVENT_TYPE_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"


class EventEnvelope(BaseModel):
    """A single immutable fact published to the event backbone."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str = Field(..., pattern=EVENT_TYPE_PATTERN, max_length=120)
    event_version: int = Field(default=1, ge=1, le=1000)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    producer: str = Field(..., min_length=1, max_length=80)
    correlation_id: str | None = Field(default=None, max_length=128)
    causation_id: str | None = Field(default=None, max_length=128)
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware (UTC)")
        return value.astimezone(UTC)

    def to_bytes(self) -> bytes:
        """Serialize for the broker. Compact JSON keeps log volume predictable."""
        return json.dumps(
            self.model_dump(mode="json"), separators=(",", ":"), sort_keys=True
        ).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes | str) -> EventEnvelope:
        raw = data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else data
        return cls.model_validate(json.loads(raw))


def new_event(
    *,
    event_type: str,
    producer: str,
    payload: dict[str, Any],
    event_version: int = 1,
    correlation_id: str | None = None,
    causation_id: str | None = None,
) -> EventEnvelope:
    """Create a new envelope with a fresh ``event_id`` and current UTC timestamp."""
    return EventEnvelope(
        event_id=uuid.uuid4(),
        event_type=event_type,
        event_version=event_version,
        timestamp=datetime.now(UTC),
        producer=producer,
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload,
    )
