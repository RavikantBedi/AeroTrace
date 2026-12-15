"""Part installation, removal and two-way genealogy, against a real database."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aerotrace_inventory import repository as repo
from aerotrace_inventory.service import InventoryService
from aerotrace_inventory.settings import InventorySettings
from aerotrace_shared.errors import ConflictError


async def _new_serialized_part(session: AsyncSession, inventory: InventoryService) -> uuid.UUID:
    catalog = await inventory.create_part_number(
        session,
        part_number=f"BATT-{uuid.uuid4().hex[:6]}",
        name="Battery Pack",
        category="power",
        description="synthetic",
        unit="EA",
        actor=None,
    )
    part = await inventory.create_part(
        session,
        part_number_id=catalog.id,
        serial_number=f"SER-{uuid.uuid4().hex[:8]}",
        lot_id=None,
        actor=None,
    )
    return part.id


@pytest.mark.asyncio
async def test_install_remove_and_traceability(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    inventory = InventoryService(InventorySettings())
    async with session_factory() as session:
        part_id = await _new_serialized_part(session, inventory)
        vehicle_a = uuid.uuid4()
        vehicle_b = uuid.uuid4()

        installation = await inventory.install_part(
            session, part_id=part_id, vehicle_id=vehicle_a, actor=None, notes="first"
        )
        assert installation.removed_at is None

        # A part cannot be installed twice at once.
        with pytest.raises(ConflictError):
            await inventory.install_part(
                session, part_id=part_id, vehicle_id=vehicle_b, actor=None, notes=""
            )

        # Vehicle -> parts (current) finds it.
        current = await repo.vehicle_parts(session, vehicle_a, include_history=False)
        assert len(current) == 1
        assert current[0][1].id == part_id

        # Remove, then reinstall on another vehicle.
        await inventory.remove_part(session, part_id=part_id, actor=None, notes="removed")
        assert await repo.get_active_installation(session, part_id) is None
        await inventory.install_part(session, part_id=part_id, vehicle_id=vehicle_b, actor=None, notes="")

        # Part -> vehicles (full history) spans both vehicles and two installations.
        history = await repo.part_installations(session, part_id)
        assert [i.vehicle_id for i in history] == [vehicle_a, vehicle_b]
        assert history[0].removed_at is not None
        assert history[1].removed_at is None

        # Vehicle A history still shows the removed installation.
        vehicle_a_history = await repo.vehicle_parts(session, vehicle_a, include_history=True)
        assert len(vehicle_a_history) == 1
        assert vehicle_a_history[0][0].removed_at is not None


@pytest.mark.asyncio
async def test_cannot_install_retired_part(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    inventory = InventoryService(InventorySettings())
    async with session_factory() as session:
        part_id = await _new_serialized_part(session, inventory)
        part = await repo.get_part(session, part_id)
        assert part is not None
        part.status = "SCRAPPED"
        await session.commit()
        with pytest.raises(ConflictError):
            await inventory.install_part(
                session, part_id=part_id, vehicle_id=uuid.uuid4(), actor=None, notes=""
            )