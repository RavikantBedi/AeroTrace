"""Topic naming and routing conventions.

Convention (ADR-0008): one topic per domain and major version,
``<prefix>.<domain>.events.v<major>``, plus a matching ``<topic>.dlq`` dead-letter
topic. Domain name, not event type, decides the topic so consumers subscribe to a
bounded set and filter on ``event_type``.
"""

from __future__ import annotations

from enum import StrEnum

TOPIC_PREFIX_DEFAULT = "aerotrace"
TOPIC_VERSION = 1


class Domain(StrEnum):
    """Bounded contexts that publish to the event backbone."""

    IDENTITY = "identity"
    VEHICLE = "vehicle"
    INVENTORY = "inventory"
    PRODUCTION = "production"
    TEST = "test"
    FLIGHT = "flight"
    TELEMETRY = "telemetry"
    ANALYTICS = "analytics"
    ISSUE = "issue"
    REPORT = "report"
    SIMULATOR = "simulator"
    AI = "ai"
    SEARCH = "search"
    NOTIFICATION = "notification"
    AUDIT = "audit"


def topic_for(domain: Domain | str, version: int = TOPIC_VERSION, prefix: str = TOPIC_PREFIX_DEFAULT) -> str:
    """Return the canonical topic name for a domain and major version."""
    domain_value = domain.value if isinstance(domain, Domain) else str(domain)
    if not domain_value or any(ch in domain_value for ch in ". "):
        raise ValueError(f"invalid domain name: {domain_value!r}")
    if version < 1:
        raise ValueError("topic version must be >= 1")
    return f"{prefix}.{domain_value}.events.v{version}"


def dlq_topic(topic: str) -> str:
    """Return the dead-letter topic for a topic name."""
    if not topic:
        raise ValueError("topic must be non-empty")
    return f"{topic}.dlq"


def topics_for(
    domains: list[Domain | str],
    version: int = TOPIC_VERSION,
    prefix: str = TOPIC_PREFIX_DEFAULT,
) -> list[str]:
    """Return canonical topic names for several domains, preserving order."""
    return [topic_for(domain, version, prefix) for domain in domains]
