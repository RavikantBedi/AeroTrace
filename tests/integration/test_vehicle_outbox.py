"""Vehicle CRUD and transactional-outbox behaviour, against a real database."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aerotrace_shared.logging import correlation_id_var
from aerotrace_shared.outbox import OutboxEvent
from aerotrace_vehicle.service import VehicleService
from aerotrace_vehicle.settings import VehicleSettings

_TOPIC = "aerotrace.vehicle.events.v1"


def _service() -> VehicleService:
    return VehicleService(VehicleSettings())


@pytest.mark.asyncio
async def test_create_vehicle_stages_one_outbox_event(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    service = _service()
    context = correlation_id_var.set("workflow-01")
    async with session_factory() as session:
        vehicle = await service.create_vehicle(
            session,
            serial_number="DEMO-UAV-001",
            model="AT-1",
            firmware_version="FW-1.4.2",
            status="ACTIVE",
            actor_id=None,
        )
        rows = (await session.execute(select(OutboxEvent))).scalars().all()

    assert vehicle.serial_number == "DEMO-UAV-001"
    assert len(rows) == 1
    assert rows[0].event_type == "vehicle.created"
    correlation_id_var.reset(context)
    assert rows[0].correlation_id == "workflow-01"
    assert rows[0].topic == _TOPIC
    assert rows[0].published_at is None


@pytest.mark.asyncio
async def test_duplicate_serial_number_rejected(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    service = _service()
    async with session_factory() as session:
        await service.create_vehicle(
            session,
            serial_number="DEMO-UAV-002",
            model="AT-1",
            firmware_version="FW-1",
            status="ACTIVE",
            actor_id=None,
        )
        with pytest.raises(ValueError):
            await service.create_vehicle(
                session,
                serial_number="DEMO-UAV-002",
                model="AT-1",
                firmware_version="FW-1",
                status="ACTIVE",
                actor_id=None,
            )


@pytest.mark.asyncio
async def test_update_stages_event_with_before_after(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    service = _service()
    async with session_factory() as session:
        vehicle = await service.create_vehicle(
            session,
            serial_number="DEMO-UAV-003",
            model="AT-1",
            firmware_version="FW-1",
            status="ACTIVE",
            actor_id=None,
        )
        await service.update_vehicle(
            session, vehicle=vehicle, changes={"status": "MAINTENANCE"}, actor_id=None
        )
        rows = (
            await session.execute(
                select(OutboxEvent).where(OutboxEvent.event_type == "vehicle.updated")
            )
        ).scalars().all()

    assert len(rows) == 1
    assert rows[0].payload["changed_fields"] == ["status"]
    assert rows[0].payload["before"] == {"status": "ACTIVE"}
    assert rows[0].payload["after"] == {"status": "MAINTENANCE"}
