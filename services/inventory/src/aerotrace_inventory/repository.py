"""Inventory data access. Callers own the transaction; no commit here."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import BomLine, BomRevision, Lot, Part, PartInstallation, PartNumber, Supplier

# --- suppliers -------------------------------------------------------------


async def get_supplier(session: AsyncSession, supplier_id: uuid.UUID) -> Supplier | None:
    return await session.get(Supplier, supplier_id)


async def get_supplier_by_code(session: AsyncSession, code: str) -> Supplier | None:
    result = await session.execute(select(Supplier).where(func.lower(Supplier.code) == code.lower()))
    return result.scalar_one_or_none()


async def create_supplier(
    session: AsyncSession, *, code: str, name: str, contact_email: str | None, actor: uuid.UUID | None
) -> Supplier:
    supplier = Supplier(code=code, name=name, contact_email=contact_email, created_by=actor)
    session.add(supplier)
    await session.flush()
    return supplier


async def list_suppliers(session: AsyncSession) -> list[Supplier]:
    result = await session.execute(select(Supplier).order_by(Supplier.code))
    return list(result.scalars().all())


# --- part numbers ----------------------------------------------------------


async def get_part_number_by_value(session: AsyncSession, part_number: str) -> PartNumber | None:
    result = await session.execute(
        select(PartNumber).where(func.lower(PartNumber.part_number) == part_number.lower())
    )
    return result.scalar_one_or_none()


async def get_part_number(session: AsyncSession, part_number_id: uuid.UUID) -> PartNumber | None:
    return await session.get(PartNumber, part_number_id)


async def create_part_number(
    session: AsyncSession,
    *,
    part_number: str,
    name: str,
    category: str,
    description: str,
    unit: str,
    actor: uuid.UUID | None,
) -> PartNumber:
    item = PartNumber(
        part_number=part_number,
        name=name,
        category=category,
        description=description,
        unit=unit,
        created_by=actor,
    )
    session.add(item)
    await session.flush()
    return item


async def list_part_numbers(session: AsyncSession, *, limit: int, offset: int) -> tuple[list[PartNumber], int]:
    total = int((await session.execute(select(func.count()).select_from(PartNumber))).scalar_one())
    result = await session.execute(
        select(PartNumber).order_by(PartNumber.part_number).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), total


# --- lots ------------------------------------------------------------------


async def create_lot(
    session: AsyncSession,
    *,
    part_number_id: uuid.UUID,
    lot_number: str,
    supplier_id: uuid.UUID | None,
    manufactured_at: datetime | None,
) -> Lot:
    lot = Lot(
        part_number_id=part_number_id,
        lot_number=lot_number,
        supplier_id=supplier_id,
        manufactured_at=manufactured_at,
    )
    session.add(lot)
    await session.flush()
    return lot


async def get_lot(session: AsyncSession, lot_id: uuid.UUID) -> Lot | None:
    return await session.get(Lot, lot_id)


# --- parts -----------------------------------------------------------------


async def get_part(session: AsyncSession, part_id: uuid.UUID) -> Part | None:
    return await session.get(Part, part_id)


async def get_part_by_serial(session: AsyncSession, serial_number: str) -> Part | None:
    result = await session.execute(select(Part).where(Part.serial_number == serial_number))
    return result.scalar_one_or_none()


async def create_part(
    session: AsyncSession,
    *,
    part_number_id: uuid.UUID,
    serial_number: str,
    lot_id: uuid.UUID | None,
    status: str,
    actor: uuid.UUID | None,
) -> Part:
    part = Part(
        part_number_id=part_number_id,
        serial_number=serial_number,
        lot_id=lot_id,
        status=status,
        created_by=actor,
    )
    session.add(part)
    await session.flush()
    return part


async def list_parts_with_catalog(
    session: AsyncSession, *, limit: int, offset: int, search: str | None = None
) -> tuple[list[tuple[Part, PartNumber]], int]:
    count_stmt = select(func.count()).select_from(Part)
    stmt = select(Part, PartNumber).join(PartNumber, PartNumber.id == Part.part_number_id)
    if search:
        like = f"%{search.lower()}%"
        condition = func.lower(Part.serial_number).like(like) | func.lower(PartNumber.part_number).like(like)
        count_stmt = select(func.count()).select_from(Part).join(
            PartNumber, PartNumber.id == Part.part_number_id
        ).where(condition)
        stmt = stmt.where(condition)
    total = int((await session.execute(count_stmt)).scalar_one())
    result = await session.execute(
        stmt.order_by(Part.serial_number).limit(limit).offset(offset)
    )
    return [(row[0], row[1]) for row in result.all()], total


# --- BOM -------------------------------------------------------------------


async def create_bom_revision(
    session: AsyncSession,
    *,
    assembly_part_number_id: uuid.UUID,
    revision_code: str,
    description: str,
    actor: uuid.UUID | None,
) -> BomRevision:
    bom = BomRevision(
        assembly_part_number_id=assembly_part_number_id,
        revision_code=revision_code,
        status="DRAFT",
        description=description,
        created_by=actor,
    )
    session.add(bom)
    await session.flush()
    return bom


async def get_bom_revision(session: AsyncSession, bom_revision_id: uuid.UUID) -> BomRevision | None:
    return await session.get(BomRevision, bom_revision_id)


async def list_bom_revisions(session: AsyncSession, *, limit: int, offset: int) -> tuple[list[BomRevision], int]:
    total = int((await session.execute(select(func.count()).select_from(BomRevision))).scalar_one())
    result = await session.execute(
        select(BomRevision).order_by(BomRevision.created_at.desc()).limit(limit).offset(offset)
    )
    return list(result.scalars().all()), total


async def add_bom_line(
    session: AsyncSession,
    *,
    bom_revision_id: uuid.UUID,
    part_number_id: uuid.UUID,
    position: str,
    quantity: int,
    is_serialized: bool,
) -> BomLine:
    line = BomLine(
        bom_revision_id=bom_revision_id,
        part_number_id=part_number_id,
        position=position,
        quantity=quantity,
        is_serialized=is_serialized,
    )
    session.add(line)
    await session.flush()
    return line


async def list_bom_lines(
    session: AsyncSession, bom_revision_id: uuid.UUID
) -> list[tuple[BomLine, PartNumber]]:
    result = await session.execute(
        select(BomLine, PartNumber)
        .join(PartNumber, PartNumber.id == BomLine.part_number_id)
        .where(BomLine.bom_revision_id == bom_revision_id)
        .order_by(BomLine.position)
    )
    return [(row[0], row[1]) for row in result.all()]


async def count_bom_lines(session: AsyncSession, bom_revision_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count()).select_from(BomLine).where(BomLine.bom_revision_id == bom_revision_id)
    )
    return int(result.scalar_one())


# --- installations / genealogy --------------------------------------------


async def get_active_installation(session: AsyncSession, part_id: uuid.UUID) -> PartInstallation | None:
    result = await session.execute(
        select(PartInstallation).where(
            PartInstallation.part_id == part_id, PartInstallation.removed_at.is_(None)
        )
    )
    return result.scalar_one_or_none()


async def create_installation(
    session: AsyncSession,
    *,
    part_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    installed_at: datetime,
    installed_by: uuid.UUID | None,
    notes: str,
) -> PartInstallation:
    installation = PartInstallation(
        part_id=part_id,
        vehicle_id=vehicle_id,
        installed_at=installed_at,
        installed_by=installed_by,
        notes=notes,
    )
    session.add(installation)
    await session.flush()
    return installation


async def vehicle_parts(
    session: AsyncSession, vehicle_id: uuid.UUID, *, include_history: bool
) -> list[tuple[PartInstallation, Part, PartNumber]]:
    stmt = (
        select(PartInstallation, Part, PartNumber)
        .join(Part, Part.id == PartInstallation.part_id)
        .join(PartNumber, PartNumber.id == Part.part_number_id)
        .where(PartInstallation.vehicle_id == vehicle_id)
    )
    if not include_history:
        stmt = stmt.where(PartInstallation.removed_at.is_(None))
    stmt = stmt.order_by(PartInstallation.installed_at.desc())
    result = await session.execute(stmt)
    return [(row[0], row[1], row[2]) for row in result.all()]


async def part_installations(
    session: AsyncSession, part_id: uuid.UUID
) -> list[PartInstallation]:
    result = await session.execute(
        select(PartInstallation)
        .where(PartInstallation.part_id == part_id)
        .order_by(PartInstallation.installed_at)
    )
    return list(result.scalars().all())