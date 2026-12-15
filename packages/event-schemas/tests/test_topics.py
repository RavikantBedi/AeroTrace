"""Topic naming convention tests."""

from __future__ import annotations

import pytest

from aerotrace_events import Domain, dlq_topic, topic_for, topics_for


def test_topic_for_domain_enum() -> None:
    assert topic_for(Domain.VEHICLE) == "aerotrace.vehicle.events.v1"


def test_topic_for_custom_prefix_and_version() -> None:
    assert topic_for("identity", version=2, prefix="x") == "x.identity.events.v2"


def test_topic_rejects_invalid_domain() -> None:
    with pytest.raises(ValueError):
        topic_for("bad domain")
    with pytest.raises(ValueError):
        topic_for("")


def test_dlq_topic() -> None:
    assert dlq_topic("aerotrace.vehicle.events.v1") == "aerotrace.vehicle.events.v1.dlq"
    with pytest.raises(ValueError):
        dlq_topic("")


def test_topics_for_preserves_order() -> None:
    assert topics_for([Domain.AUDIT, Domain.VEHICLE]) == [
        "aerotrace.audit.events.v1",
        "aerotrace.vehicle.events.v1",
    ]
