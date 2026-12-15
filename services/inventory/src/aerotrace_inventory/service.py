"""Inventory business logic: catalog, BOM, installation genealogy, outbox events."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_events import Domain, new_event, topic_for
from aerotrace_shared.errors import BadRequestError, ConflictError, NotFoundError
from aerotrace_shared.outbox import add_event

from . import repository as repo
from .models import BomLine, BomRevision, Lot, Part, PartInstallation, PartNumber, Supplier
from .settings import InventorySettings


class InventoryService:
    """Inventory operations; every important state change emits a versioned event."""

    def __init__(self, settings: InventorySettings) -> None:
        self._settings = settings

    def _stage(self, session: AsyncSession, *, event_type: str, payload: dict[str, Any], key: str) -> None:
        envelope = new_event(
            event_type=event_type, producer=self._settings.service_name, payload=payload
        )
        add_event(session, envelope, topic=topic_for(Domain.INVENTORY), partition_key=key)

    # --- catalog -----------------------------------------------------------

    async def create_supplier(
        self, session: AsyncSession, *, code: str, name: str, contact_email: str | None, actor: uuid.UUID | None
    ) -> Supplier:
        if await repo.get_supplier_by_code(session, code) is not None:
            raise ConflictError("A supplier with that code already exists")
        supplier = await repo.create_supplier(
            session, code=code, name=name, contact_email=contact_email, actor=actor
        )
        self._stage(
            session,
            event_type="supplier.created",
            payload={
                "supplier_id": str(supplier.id),
                "code": supplier.code,
                "name": supplier.name,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(supplier.id),
        )
        await session.commit()
        await session.refresh(supplier)
        return supplier

    async def create_part_number(
        self,
        session: AsyncSession,
        *,
        part_number: str,
        name: str,
        category: str,
        description: str,
        unit: str,
        actor: uuid.UUID | None,
    ) -> PartNumber:
        if await repo.get_part_number_by_value(session, part_number) is not None:
            raise ConflictError("A part number with that value already exists")
        item = await repo.create_part_number(
            session,
            part_number=part_number,
            name=name,
            category=category,
            description=description,
            unit=unit,
            actor=actor,
        )
        self._stage(
            session,
            event_type="part_number.created",
            payload={
                "part_number_id": str(item.id),
                "part_number": item.part_number,
                "name": item.name,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(item.id),
        )
        await session.commit()
        await session.refresh(item)
        return item

    async def create_lot(
        self,
        session: AsyncSession,
        *,
        part_number_id: uuid.UUID,
        lot_number: str,
        supplier_id: uuid.UUID | None,
        manufactured_at: datetime | None,
    ) -> Lot:
        if await repo.get_part_number(session, part_number_id) is None:
            raise NotFoundError("Part number not found")
        if supplier_id is not None and await repo.get_supplier(session, supplier_id) is None:
            raise NotFoundError("Supplier not found")
        lot = await repo.create_lot(
            session,
            part_number_id=part_number_id,
            lot_number=lot_number,
            supplier_id=supplier_id,
            manufactured_at=manufactured_at,
        )
        self._stage(
            session,
            event_type="lot.created",
            payload={
                "lot_id": str(lot.id),
                "part_number_id": str(part_number_id),
                "lot_number": lot.lot_number,
                "supplier_id": str(supplier_id) if supplier_id else None,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(lot.id),
        )
        await session.commit()
        await session.refresh(lot)
        return lot

    async def create_part(
        self,
        session: AsyncSession,
        *,
        part_number_id: uuid.UUID,
        serial_number: str,
        lot_id: uuid.UUID | None,
        actor: uuid.UUID | None,
    ) -> Part:
        if await repo.get_part_number(session, part_number_id) is None:
            raise NotFoundError("Part number not found")
        if lot_id is not None:
            lot = await repo.get_lot(session, lot_id)
            if lot is None or lot.part_number_id != part_number_id:
                raise BadRequestError("Lot does not belong to the given part number")
        if await repo.get_part_by_serial(session, serial_number) is not None:
            raise ConflictError("A part with that serial number already exists")
        part = await repo.create_part(
            session,
            part_number_id=part_number_id,
            serial_number=serial_number,
            lot_id=lot_id,
            status="IN_STOCK",
            actor=actor,
        )
        self._stage(
            session,
            event_type="part.created",
            payload={
                "part_id": str(part.id),
                "part_number_id": str(part_number_id),
                "serial_number": part.serial_number,
                "status": part.status,
                "lot_id": str(lot_id) if lot_id else None,
                "created_by": str(actor) if actor else None,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(part.id),
        )
        await session.commit()
        await session.refresh(part)
        return part

    # --- BOM ---------------------------------------------------------------

    async def create_bom_revision(
        self,
        session: AsyncSession,
        *,
        assembly_part_number_id: uuid.UUID,
        revision_code: str,
        description: str,
        actor: uuid.UUID | None,
    ) -> BomRevision:
        if await repo.get_part_number(session, assembly_part_number_id) is None:
            raise NotFoundError("Assembly part number not found")
        bom = await repo.create_bom_revision(
            session,
            assembly_part_number_id=assembly_part_number_id,
            revision_code=revision_code,
            description=description,
            actor=actor,
        )
        self._stage(
            session,
            event_type="bom.revision.created",
            payload={
                "bom_revision_id": str(bom.id),
                "assembly_part_number_id": str(assembly_part_number_id),
                "revision_code": bom.revision_code,
                "status": bom.status,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(bom.id),
        )
        await session.commit()
        await session.refresh(bom)
        return bom

    async def add_bom_line(
        self,
        session: AsyncSession,
        *,
        bom: BomRevision,
        part_number_id: uuid.UUID,
        position: str,
        quantity: int,
        is_serialized: bool,
        actor: uuid.UUID | None = None,
    ) -> BomLine:
        await session.refresh(bom, with_for_update=True)
        if bom.status != "DRAFT":
            raise ConflictError("Only DRAFT BOM revisions can be edited")
        if await repo.get_part_number(session, part_number_id) is None:
            raise NotFoundError("Part number not found")
        if part_number_id == bom.assembly_part_number_id:
            raise BadRequestError("An assembly cannot contain itself")
        if not 1 <= quantity <= 10000:
            raise BadRequestError("Quantity must be between 1 and 10000")
        existing = await repo.list_bom_lines(session, bom.id)
        if any(line.position == position for line, _ in existing):
            raise ConflictError(f"BOM position {position!r} already exists")
        line = await repo.add_bom_line(
            session,
            bom_revision_id=bom.id,
            part_number_id=part_number_id,
            position=position,
            quantity=quantity,
            is_serialized=is_serialized,
        )
        self._stage(
            session,
            event_type="bom.line.added",
            payload={
                "bom_revision_id": str(bom.id),
                "line_id": str(line.id),
                "part_number_id": str(part_number_id),
                "quantity": quantity,
                "created_by": str(actor) if actor else None,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(bom.id),
        )
        await session.commit()
        await session.refresh(line)
        return line

    async def validate_bom(self, session: AsyncSession, bom: BomRevision) -> list[str]:
        errors: list[str] = []
        lines = await repo.list_bom_lines(session, bom.id)
        if not lines:
            errors.append("BOM revision has no lines")
        positions = [line.position for line, _ in lines]
        if len(positions) != len(set(positions)):
            errors.append("BOM revision has duplicate positions")
        for line, _ in lines:
            if line.part_number_id == bom.assembly_part_number_id:
                errors.append(f"Line {line.position} references its own assembly")
            if not 1 <= line.quantity <= 10000:
                errors.append(f"Line {line.position} has invalid quantity")
        if bom.status == "OBSOLETE":
            errors.append("BOM revision is obsolete")
        return errors

    async def release_bom(
        self, session: AsyncSession, *, bom: BomRevision, actor: uuid.UUID | None
    ) -> BomRevision:
        await session.refresh(bom, with_for_update=True)
        if bom.status != "DRAFT":
            raise ConflictError("Only DRAFT BOM revisions can be released")
        errors = await self.validate_bom(session, bom)
        if errors:
            raise BadRequestError("BOM validation failed: " + "; ".join(errors))
        bom.status = "RELEASED"
        bom.released_at = datetime.now(UTC)
        line_count = await repo.count_bom_lines(session, bom.id)
        self._stage(
            session,
            event_type="bom.revision.released",
            payload={
                "bom_revision_id": str(bom.id),
                "assembly_part_number_id": str(bom.assembly_part_number_id),
                "revision_code": bom.revision_code,
                "line_count": line_count,
                "released_at": bom.released_at.isoformat(),
            },
            key=str(bom.id),
        )
        await session.commit()
        await session.refresh(bom)
        return bom

    # --- installation / genealogy -----------------------------------------

    async def install_part(
        self,
        session: AsyncSession,
        *,
        part_id: uuid.UUID,
        vehicle_id: uuid.UUID,
        actor: uuid.UUID | None,
        notes: str,
    ) -> PartInstallation:
        part = await session.get(Part, part_id, with_for_update=True, populate_existing=True)
        if part is None:
            raise NotFoundError("Part not found")
        if part.status in {"RETIRED", "SCRAPPED"}:
            raise ConflictError(f"Part is {part.status} and cannot be installed")
        if await repo.get_active_installation(session, part_id) is not None:
            raise ConflictError("Part is already installed on a vehicle")
        installed_at = datetime.now(UTC)
        installation = await repo.create_installation(
            session,
            part_id=part_id,
            vehicle_id=vehicle_id,
            installed_at=installed_at,
            installed_by=actor,
            notes=notes,
        )
        part.status = "INSTALLED"
        self._stage(
            session,
            event_type="part.installed",
            payload={
                "part_id": str(part_id),
                "vehicle_id": str(vehicle_id),
                "installation_id": str(installation.id),
                "installed_by": str(actor) if actor else None,
                "installed_at": installed_at.isoformat(),
            },
            key=str(part_id),
        )
        await session.commit()
        await session.refresh(installation)
        return installation

    async def remove_part(
        self,
        session: AsyncSession,
        *,
        part_id: uuid.UUID,
        actor: uuid.UUID | None,
        notes: str,
    ) -> PartInstallation:
        part = await session.get(Part, part_id, with_for_update=True, populate_existing=True)
        if part is None:
            raise NotFoundError("Part not found")
        installation = await repo.get_active_installation(session, part_id)
        if installation is None:
            raise ConflictError("Part is not currently installed")
        removed_at = datetime.now(UTC)
        installation.removed_at = removed_at
        installation.removed_by = actor
        if notes:
            installation.notes = notes
        part.status = "IN_STOCK"
        self._stage(
            session,
            event_type="part.removed",
            payload={
                "part_id": str(part_id),
                "vehicle_id": str(installation.vehicle_id),
                "installation_id": str(installation.id),
                "removed_by": str(actor) if actor else None,
                "removed_at": removed_at.isoformat(),
            },
            key=str(part_id),
        )
        await session.commit()
        await session.refresh(installation)
        return installation