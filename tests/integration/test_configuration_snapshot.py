"""Configuration revisions and immutable snapshots, against a real database."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.attributes import set_committed_value

from aerotrace_shared.errors import ConflictError
from aerotrace_vehicle import repository as repo
from aerotrace_vehicle.service import ConfigurationService, VehicleService
from aerotrace_vehicle.settings import VehicleSettings


def _services() -> tuple[VehicleService, ConfigurationService]:
    settings = VehicleSettings()
    return VehicleService(settings), ConfigurationService(settings)


@pytest.mark.asyncio
async def test_snapshot_is_hashed_frozen_and_immutable(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    vehicles, configs = _services()
    async with session_factory() as session:
        vehicle = await vehicles.create_vehicle(
            session,
            serial_number="DEMO-UAV-001",
            model="AT-1",
            firmware_version="FW-1",
            status="ACTIVE",
            actor_id=None,
        )
        revision = await configs.create_revision(
            session,
            vehicle=vehicle,
            firmware_version="FW-1.4.2",
            autopilot_config={"loop": "pid", "gains": [1, 2, 3]},
            payload_config={"camera": True},
            bom_revision_id=None,
            notes="baseline",
            actor=None,
        )
        assert revision.revision_number == 1
        assert revision.status == "DRAFT"

        snapshot = await configs.freeze(session, revision=revision, actor=None)
        expected = ConfigurationService.snapshot_hash(
            vehicle_id=vehicle.id,
            revision_number=1,
            firmware_version="FW-1.4.2",
            autopilot_config={"loop": "pid", "gains": [1, 2, 3]},
            payload_config={"camera": True},
            bom_revision_id=None,
        )
        assert snapshot.snapshot_hash == expected
        assert revision.status == "FROZEN"

        # Simulate a stale draft loaded by a separate request before freeze.
        set_committed_value(revision, "status", "DRAFT")
        with pytest.raises(ConflictError):
            await configs.freeze(session, revision=revision, actor=None)
        set_committed_value(revision, "status", "DRAFT")
        with pytest.raises(ConflictError):
            await configs.update_revision(
                session, revision=revision, changes={"firmware_version": "FW-9"}
            )

        # History is preserved and the next revision increments.
        revision2 = await configs.create_revision(
            session,
            vehicle=vehicle,
            firmware_version="FW-1.5.0",
            autopilot_config={},
            payload_config={},
            bom_revision_id=None,
            notes="tuning",
            actor=None,
        )
        revisions = await repo.list_configurations(session, vehicle.id)
        snapshots = await repo.list_snapshots(session, vehicle.id)

    assert revision2.revision_number == 2
    assert [r.revision_number for r in revisions] == [1, 2]
    assert len(snapshots) == 1
    assert snapshots[0].configuration_id == revision.id


@pytest.mark.asyncio
async def test_vehicle_with_configuration_history_cannot_be_deleted(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    vehicles, configs = _services()
    async with session_factory() as session:
        vehicle = await vehicles.create_vehicle(
            session,
            serial_number="DEMO-UAV-DEL",
            model="AT-1",
            firmware_version="FW-1",
            status="ACTIVE",
            actor_id=None,
        )
        await configs.create_revision(
            session,
            vehicle=vehicle,
            firmware_version="FW-1",
            autopilot_config={},
            payload_config={},
            bom_revision_id=None,
            notes="",
            actor=None,
        )
        # Deleting the airframe must not destroy the configuration history.
        with pytest.raises(ConflictError):
            await vehicles.delete_vehicle(session, vehicle=vehicle)

        # A vehicle with no configuration history is still deletable.
        spare = await vehicles.create_vehicle(
            session,
            serial_number="DEMO-UAV-SPARE",
            model="AT-1",
            firmware_version="FW-1",
            status="ACTIVE",
            actor_id=None,
        )
        await vehicles.delete_vehicle(session, vehicle=spare)


@pytest.mark.asyncio
async def test_snapshot_hash_is_deterministic_and_content_sensitive(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    vehicles, configs = _services()
    async with session_factory() as session:
        vehicle = await vehicles.create_vehicle(
            session,
            serial_number="DEMO-UAV-002",
            model="AT-1",
            firmware_version="FW-1",
            status="ACTIVE",
            actor_id=None,
        )
        rev_a = await configs.create_revision(
            session,
            vehicle=vehicle,
            firmware_version="FW-1",
            autopilot_config={"b": 2, "a": 1},
            payload_config={},
            bom_revision_id=None,
            notes="",
            actor=None,
        )
        snap_a = await configs.freeze(session, revision=rev_a, actor=None)
        # Recompute for an equivalent canonical ordering: identical hash.
        same = ConfigurationService.snapshot_hash(
            vehicle_id=vehicle.id,
            revision_number=1,
            firmware_version="FW-1",
            autopilot_config={"a": 1, "b": 2},
            payload_config={},
            bom_revision_id=None,
        )
        changed = ConfigurationService.snapshot_hash(
            vehicle_id=vehicle.id,
            revision_number=1,
            firmware_version="FW-1",
            autopilot_config={"a": 1, "b": 3},
            payload_config={},
            bom_revision_id=None,
        )
    assert snap_a.snapshot_hash == same
    assert snap_a.snapshot_hash != changed