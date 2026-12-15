"""Audit consumer idempotency, against a real database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aerotrace_audit.consumer import make_handler
from aerotrace_audit.models import AuditEvent
from aerotrace_events import EventEnvelope, new_event
from aerotrace_shared.idempotency import ProcessedEvent
from aerotrace_shared.kafka import MessageContext


def _vehicle_created_envelope(event_id: uuid.UUID | None = None) -> EventEnvelope:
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
    if event_id is not None:
        envelope = envelope.model_copy(update={"event_id": event_id})
    return envelope


def _context(offset: int) -> MessageContext:
    return MessageContext(
        topic="aerotrace.vehicle.events.v1",
        partition=0,
        offset=offset,
        key=None,
        headers={},
    )


@pytest.mark.asyncio
async def test_duplicate_delivery_records_one_row(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    handler = make_handler(session_factory)
    envelope = _vehicle_created_envelope()

    await handler(envelope, _context(offset=1))
    await handler(envelope, _context(offset=2))  # redelivery of the same event_id

    async with session_factory() as session:
        audit_count = (
            await session.execute(select(func.count()).select_from(AuditEvent))
        ).scalar_one()
        processed_count = (
            await session.execute(select(func.count()).select_from(ProcessedEvent))
        ).scalar_one()
        record = (await session.execute(select(AuditEvent))).scalar_one()

    assert audit_count == 1
    assert processed_count == 1
    assert record.action == "vehicle.create"
    assert record.resource_type == "vehicle"
    assert record.source_event_id == envelope.event_id


@pytest.mark.asyncio
async def test_distinct_events_each_recorded(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    handler = make_handler(session_factory)
    await handler(_vehicle_created_envelope(), _context(offset=1))
    await handler(_vehicle_created_envelope(), _context(offset=2))

    async with session_factory() as session:
        audit_count = (
            await session.execute(select(func.count()).select_from(AuditEvent))
        ).scalar_one()
    assert audit_count == 2
