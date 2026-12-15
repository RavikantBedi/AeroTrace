"""BOM revision creation, validation and release, against a real database."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.attributes import set_committed_value

from aerotrace_inventory.service import InventoryService
from aerotrace_inventory.settings import InventorySettings
from aerotrace_shared.errors import BadRequestError, ConflictError


@pytest.mark.asyncio
async def test_bom_validation_release_and_immutability(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    inventory = InventoryService(InventorySettings())
    async with session_factory() as session:
        assembly = await inventory.create_part_number(
            session,
            part_number=f"ASM-{uuid.uuid4().hex[:6]}",
            name="Frame Assembly",
            category="structure",
            description="",
            unit="EA",
            actor=None,
        )
        motor = await inventory.create_part_number(
            session,
            part_number=f"MOTOR-{uuid.uuid4().hex[:6]}",
            name="Motor",
            category="propulsion",
            description="",
            unit="EA",
            actor=None,
        )
        bom = await inventory.create_bom_revision(
            session,
            assembly_part_number_id=assembly.id,
            revision_code="A",
            description="initial",
            actor=None,
        )
        assert bom.status == "DRAFT"

        # Empty BOM is invalid and cannot be released.
        errors = await inventory.validate_bom(session, bom)
        assert errors
        with pytest.raises(BadRequestError):
            await inventory.release_bom(session, bom=bom, actor=None)

        for component, quantity in [(assembly.id, 1), (motor.id, 0), (motor.id, 10001)]:
            with pytest.raises(BadRequestError):
                await inventory.add_bom_line(
                    session, bom=bom, part_number_id=component, position="M1",
                    quantity=quantity, is_serialized=True,
                )

        # Add a line; duplicate positions are rejected.
        await inventory.add_bom_line(
            session, bom=bom, part_number_id=motor.id, position="M1", quantity=2, is_serialized=True
        )
        with pytest.raises(ConflictError):
            await inventory.add_bom_line(
                session, bom=bom, part_number_id=motor.id, position="M1", quantity=1, is_serialized=True
            )

        assert await inventory.validate_bom(session, bom) == []
        released = await inventory.release_bom(session, bom=bom, actor=None)
        assert released.status == "RELEASED"
        assert released.released_at is not None

        # A writer that read the draft before release must recheck persisted state.
        set_committed_value(bom, "status", "DRAFT")
        with pytest.raises(ConflictError):
            await inventory.add_bom_line(
                session, bom=bom, part_number_id=motor.id, position="M2", quantity=1, is_serialized=True
            )