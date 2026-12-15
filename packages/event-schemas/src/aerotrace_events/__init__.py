"""AeroTrace versioned event contracts.

The event backbone is the only cross-service channel for business propagation. Every
event is wrapped in :class:`EventEnvelope` and validated against a registered payload
model before a consumer acts on it.
"""

from __future__ import annotations

from .envelope import EventEnvelope, new_event
from .registry import (
    EVENT_TYPES,
    EventTypeSpec,
    UnknownEventTypeError,
    get_event_spec,
    parse_payload,
    specs_for_domain,
)
from .topics import (
    TOPIC_PREFIX_DEFAULT,
    TOPIC_VERSION,
    Domain,
    dlq_topic,
    topic_for,
    topics_for,
)

__all__ = [
    "EVENT_TYPES",
    "TOPIC_PREFIX_DEFAULT",
    "TOPIC_VERSION",
    "Domain",
    "EventEnvelope",
    "EventTypeSpec",
    "UnknownEventTypeError",
    "dlq_topic",
    "get_event_spec",
    "new_event",
    "parse_payload",
    "specs_for_domain",
    "topic_for",
    "topics_for",
]
