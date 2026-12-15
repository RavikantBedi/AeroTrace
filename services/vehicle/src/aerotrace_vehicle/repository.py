"""Vehicle data access. Callers own the transaction."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ConfigurationRevision, ConfigurationSnapshot, Vehicle


async def get_by_id(session: AsyncSession, vehicle_id: uuid.UUID) -> Vehicle | None:
    return await session.get(Vehicle, vehicle_id)


async def get_by_serial(session: AsyncSession, serial_number: str) -> Vehicle | None:
    result = await session.execute(
        select(Vehicle).where(Vehicle.serial_number == serial_number)
    )
    return result.scalar_one_or_none()


async def list_vehicles(
    session: AsyncSession,
    *,
    limit: int,
    offset: int,
    status: str | None = None,
    search: str | None = None,
) -> tuple[list[Vehicle], int]:
    conditions = []
    if status:
        conditions.append(Vehicle.status == status.upper())
    if search:
        like = f"%{search.lower()}%"
        conditions.append(
            func.lower(Vehicle.serial_number).like(like) | func.lower(Vehicle.model).like(like)
        )
    count_stmt = select(func.count()).select_from(Vehicle)
    list_stmt = select(Vehicle)
    for condition in conditions:
        count_stmt = count_stmt.where(condition)
        list_stmt = list_stmt.where(condition)
    total = int((await session.execute(count_stmt)).scalar_one())
    result = await session.execute(
        list_stmt.order_by(Vehicle.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), total


async def create(
    session: AsyncSession,
    *,
    serial_number: str,
    model: str,
    firmware_version: str,
    status: str,
    created_by: uuid.UUID | None,
) -> Vehicle:
    vehicle = Vehicle(
        serial_number=serial_number,
        model=model,
        firmware_version=firmware_version,
        status=status,
        created_by=created_by,
    )
    session.add(vehicle)
    await session.flush()
    return vehicle


# --- configurations --------------------------------------------------------


async def next_revision_number(session: AsyncSession, vehicle_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.coalesce(func.max(ConfigurationRevision.revision_number), 0)).where(
            ConfigurationRevision.vehicle_id == vehicle_id
        )
    )
    return int(result.scalar_one()) + 1


async def create_configuration(
    session: AsyncSession,
    *,
    vehicle_id: uuid.UUID,
    revision_number: int,
    firmware_version: str,
    autopilot_config: dict[str, Any],
    payload_config: dict[str, Any],
    bom_revision_id: uuid.UUID | None,
    notes: str,
    actor: uuid.UUID | None,
) -> ConfigurationRevision:
    revision = ConfigurationRevision(
        vehicle_id=vehicle_id,
        revision_number=revision_number,
        firmware_version=firmware_version,
        autopilot_config=autopilot_config,
        payload_config=payload_config,
        bom_revision_id=bom_revision_id,
        status="DRAFT",
        notes=notes,
        created_by=actor,
    )
    session.add(revision)
    await session.flush()
    return revision


async def get_configuration(
    session: AsyncSession, configuration_id: uuid.UUID
) -> ConfigurationRevision | None:
    return await session.get(ConfigurationRevision, configuration_id)


async def list_configurations(
    session: AsyncSession, vehicle_id: uuid.UUID
) -> list[ConfigurationRevision]:
    result = await session.execute(
        select(ConfigurationRevision)
        .where(ConfigurationRevision.vehicle_id == vehicle_id)
        .order_by(ConfigurationRevision.revision_number)
    )
    return list(result.scalars().all())


async def create_snapshot(
    session: AsyncSession,
    *,
    vehicle_id: uuid.UUID,
    configuration_id: uuid.UUID,
    revision_number: int,
    firmware_version: str,
    autopilot_config: dict[str, Any],
    payload_config: dict[str, Any],
    bom_revision_id: uuid.UUID | None,
    snapshot_hash: str,
    actor: uuid.UUID | None,
) -> ConfigurationSnapshot:
    snapshot = ConfigurationSnapshot(
        vehicle_id=vehicle_id,
        configuration_id=configuration_id,
        revision_number=revision_number,
        firmware_version=firmware_version,
        autopilot_config=autopilot_config,
        payload_config=payload_config,
        bom_revision_id=bom_revision_id,
        snapshot_hash=snapshot_hash,
        created_by=actor,
    )
    session.add(snapshot)
    await session.flush()
    return snapshot


async def get_snapshot(session: AsyncSession, snapshot_id: uuid.UUID) -> ConfigurationSnapshot | None:
    return await session.get(ConfigurationSnapshot, snapshot_id)


async def count_configuration_history(session: AsyncSession, vehicle_id: uuid.UUID) -> int:
    """Count configuration revisions and snapshots recorded for a vehicle."""
    revisions = await session.execute(
        select(func.count())
        .select_from(ConfigurationRevision)
        .where(ConfigurationRevision.vehicle_id == vehicle_id)
    )
    snapshots = await session.execute(
        select(func.count())
        .select_from(ConfigurationSnapshot)
        .where(ConfigurationSnapshot.vehicle_id == vehicle_id)
    )
    return int(revisions.scalar_one()) + int(snapshots.scalar_one())


async def list_snapshots(
    session: AsyncSession, vehicle_id: uuid.UUID
) -> list[ConfigurationSnapshot]:
    result = await session.execute(
        select(ConfigurationSnapshot)
        .where(ConfigurationSnapshot.vehicle_id == vehicle_id)
        .order_by(ConfigurationSnapshot.revision_number)
    )
    return list(result.scalars().all())
