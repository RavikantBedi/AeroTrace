"""Inventory HTTP surface: catalog, BOM, installation and genealogy."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.db import clamp_pagination
from aerotrace_shared.errors import ConflictError, NotFoundError
from aerotrace_shared.security import AccessTokenClaims, require_permissions

from . import repository as repo
from .models import BomLine, BomRevision, Lot, Part, PartInstallation, PartNumber, Supplier
from .service import InventoryService

router = APIRouter()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
        except IntegrityError as exc:
            await session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise ConflictError("Inventory record already exists") from exc
            raise
        except Exception:
            await session.rollback()
            raise


def get_service(request: Request) -> InventoryService:
    return request.app.state.inventory_service


def actor_id(claims: AccessTokenClaims) -> uuid.UUID | None:
    try:
        return uuid.UUID(claims.sub)
    except ValueError:
        return None


# --- schemas ---------------------------------------------------------------


class SupplierCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    contact_email: str | None = Field(default=None, max_length=320)


class SupplierResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    contact_email: str | None

    @classmethod
    def of(cls, s: Supplier) -> SupplierResponse:
        return cls(id=s.id, code=s.code, name=s.name, contact_email=s.contact_email)


class PartNumberCreate(BaseModel):
    part_number: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=500)
    unit: str = Field(default="EA", max_length=16)


class PartNumberResponse(BaseModel):
    id: uuid.UUID
    part_number: str
    name: str
    category: str
    unit: str

    @classmethod
    def of(cls, p: PartNumber) -> PartNumberResponse:
        return cls(id=p.id, part_number=p.part_number, name=p.name, category=p.category, unit=p.unit)


class LotCreate(BaseModel):
    part_number_id: uuid.UUID
    lot_number: str = Field(min_length=1, max_length=64)
    supplier_id: uuid.UUID | None = None
    manufactured_at: datetime | None = None


class LotResponse(BaseModel):
    id: uuid.UUID
    part_number_id: uuid.UUID
    lot_number: str
    supplier_id: uuid.UUID | None

    @classmethod
    def of(cls, lot: Lot) -> LotResponse:
        return cls(
            id=lot.id,
            part_number_id=lot.part_number_id,
            lot_number=lot.lot_number,
            supplier_id=lot.supplier_id,
        )


class PartCreate(BaseModel):
    part_number_id: uuid.UUID
    serial_number: str = Field(min_length=1, max_length=64)
    lot_id: uuid.UUID | None = None


class PartResponse(BaseModel):
    id: uuid.UUID
    part_number_id: uuid.UUID
    part_number: str
    name: str
    serial_number: str
    status: str
    lot_id: uuid.UUID | None


class BomRevisionCreate(BaseModel):
    assembly_part_number_id: uuid.UUID
    revision_code: str = Field(min_length=1, max_length=40)
    description: str = Field(default="", max_length=500)


class BomLineCreate(BaseModel):
    part_number_id: uuid.UUID
    position: str = Field(min_length=1, max_length=40)
    quantity: int = Field(default=1, ge=1, le=10000)
    is_serialized: bool = True


class BomLineResponse(BaseModel):
    id: uuid.UUID
    part_number_id: uuid.UUID
    part_number: str
    name: str
    position: str
    quantity: int
    is_serialized: bool

    @classmethod
    def of(cls, line: BomLine, catalog: PartNumber) -> BomLineResponse:
        return cls(
            id=line.id,
            part_number_id=line.part_number_id,
            part_number=catalog.part_number,
            name=catalog.name,
            position=line.position,
            quantity=line.quantity,
            is_serialized=line.is_serialized,
        )


class BomRevisionResponse(BaseModel):
    id: uuid.UUID
    assembly_part_number_id: uuid.UUID
    revision_code: str
    status: str
    released_at: datetime | None

    @classmethod
    def of(cls, bom: BomRevision) -> BomRevisionResponse:
        return cls(
            id=bom.id,
            assembly_part_number_id=bom.assembly_part_number_id,
            revision_code=bom.revision_code,
            status=bom.status,
            released_at=bom.released_at,
        )


class BomDetailResponse(BomRevisionResponse):
    lines: list[BomLineResponse]


class BomValidationResponse(BaseModel):
    bom_revision_id: uuid.UUID
    valid: bool
    line_count: int
    errors: list[str]


class InstallRequest(BaseModel):
    part_id: uuid.UUID
    vehicle_id: uuid.UUID
    notes: str = Field(default="", max_length=500)


class RemoveRequest(BaseModel):
    part_id: uuid.UUID
    notes: str = Field(default="", max_length=500)


class InstallationResponse(BaseModel):
    id: uuid.UUID
    part_id: uuid.UUID
    vehicle_id: uuid.UUID
    installed_at: datetime
    removed_at: datetime | None

    @classmethod
    def of(cls, i: PartInstallation) -> InstallationResponse:
        return cls(
            id=i.id,
            part_id=i.part_id,
            vehicle_id=i.vehicle_id,
            installed_at=i.installed_at,
            removed_at=i.removed_at,
        )


class VehiclePartResponse(BaseModel):
    lot_id: uuid.UUID | None
    part_number_id: uuid.UUID
    installation_id: uuid.UUID
    part_id: uuid.UUID
    serial_number: str
    part_number: str
    name: str
    installed_at: datetime
    removed_at: datetime | None


class PartVehicleResponse(BaseModel):
    vehicle_id: uuid.UUID
    installation_id: uuid.UUID
    installed_at: datetime
    removed_at: datetime | None


class PartPage(BaseModel):
    items: list[PartResponse]
    total: int
    limit: int
    offset: int


# --- suppliers -------------------------------------------------------------


@router.post("/api/v1/suppliers", response_model=SupplierResponse, status_code=201, tags=["catalog"])
async def create_supplier(
    payload: SupplierCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("supplier:write"))],
) -> SupplierResponse:
    supplier = await service.create_supplier(
        session,
        code=payload.code,
        name=payload.name,
        contact_email=payload.contact_email,
        actor=actor_id(claims),
    )
    return SupplierResponse.of(supplier)


@router.get("/api/v1/suppliers", response_model=list[SupplierResponse], tags=["catalog"])
async def list_suppliers(
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("supplier:read"))],
) -> list[SupplierResponse]:
    return [SupplierResponse.of(s) for s in await repo.list_suppliers(session)]


# --- part numbers ----------------------------------------------------------


@router.post("/api/v1/part-numbers", response_model=PartNumberResponse, status_code=201, tags=["catalog"])
async def create_part_number(
    payload: PartNumberCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("part:write"))],
) -> PartNumberResponse:
    item = await service.create_part_number(
        session,
        part_number=payload.part_number,
        name=payload.name,
        category=payload.category,
        description=payload.description,
        unit=payload.unit,
        actor=actor_id(claims),
    )
    return PartNumberResponse.of(item)


@router.get("/api/v1/part-numbers", response_model=dict[str, Any], tags=["catalog"])
async def list_part_numbers(
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:read"))],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    safe_limit, safe_offset = clamp_pagination(limit, offset)
    items, total = await repo.list_part_numbers(session, limit=safe_limit, offset=safe_offset)
    return {
        "items": [PartNumberResponse.of(item).model_dump(mode="json") for item in items],
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
    }


# --- lots ------------------------------------------------------------------


@router.post("/api/v1/lots", response_model=LotResponse, status_code=201, tags=["catalog"])
async def create_lot(
    payload: LotCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:write"))],
) -> LotResponse:
    lot = await service.create_lot(
        session,
        part_number_id=payload.part_number_id,
        lot_number=payload.lot_number,
        supplier_id=payload.supplier_id,
        manufactured_at=payload.manufactured_at,
    )
    return LotResponse.of(lot)


# --- parts -----------------------------------------------------------------


async def _part_response(session: AsyncSession, part: Part) -> PartResponse:
    catalog = await repo.get_part_number(session, part.part_number_id)
    if catalog is None:  # pragma: no cover - FK guarantees existence
        raise NotFoundError("Part number not found")
    return PartResponse(
        id=part.id,
        part_number_id=part.part_number_id,
        part_number=catalog.part_number,
        name=catalog.name,
        serial_number=part.serial_number,
        status=part.status,
        lot_id=part.lot_id,
    )


@router.post("/api/v1/parts", response_model=PartResponse, status_code=201, tags=["parts"])
async def create_part(
    payload: PartCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("part:write"))],
) -> PartResponse:
    part = await service.create_part(
        session,
        part_number_id=payload.part_number_id,
        serial_number=payload.serial_number,
        lot_id=payload.lot_id,
        actor=actor_id(claims),
    )
    return await _part_response(session, part)


@router.get("/api/v1/parts", response_model=PartPage, tags=["parts"])
async def list_parts(
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:read"))],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=80)] = None,
) -> PartPage:
    safe_limit, safe_offset = clamp_pagination(limit, offset)
    rows, total = await repo.list_parts_with_catalog(
        session, limit=safe_limit, offset=safe_offset, search=search
    )
    items = [
        PartResponse(
            id=part.id,
            part_number_id=part.part_number_id,
            part_number=catalog.part_number,
            name=catalog.name,
            serial_number=part.serial_number,
            status=part.status,
            lot_id=part.lot_id,
        )
        for part, catalog in rows
    ]
    return PartPage(items=items, total=total, limit=safe_limit, offset=safe_offset)


@router.get("/api/v1/parts/{part_id}", response_model=PartResponse, tags=["parts"])
async def get_part(
    part_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:read"))],
) -> PartResponse:
    part = await repo.get_part(session, part_id)
    if part is None:
        raise NotFoundError("Part not found")
    return await _part_response(session, part)


# --- BOM -------------------------------------------------------------------


@router.post("/api/v1/boms", response_model=BomRevisionResponse, status_code=201, tags=["bom"])
async def create_bom(
    payload: BomRevisionCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("bom:write"))],
) -> BomRevisionResponse:
    bom = await service.create_bom_revision(
        session,
        assembly_part_number_id=payload.assembly_part_number_id,
        revision_code=payload.revision_code,
        description=payload.description,
        actor=actor_id(claims),
    )
    return BomRevisionResponse.of(bom)


@router.get("/api/v1/boms", response_model=dict[str, Any], tags=["bom"])
async def list_boms(
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("bom:read"))],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    safe_limit, safe_offset = clamp_pagination(limit, offset)
    items, total = await repo.list_bom_revisions(session, limit=safe_limit, offset=safe_offset)
    return {
        "items": [BomRevisionResponse.of(b).model_dump(mode="json") for b in items],
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
    }


async def _bom_or_404(session: AsyncSession, bom_revision_id: uuid.UUID) -> BomRevision:
    bom = await repo.get_bom_revision(session, bom_revision_id)
    if bom is None:
        raise NotFoundError("BOM revision not found")
    return bom


@router.get("/api/v1/boms/{bom_revision_id}", response_model=BomDetailResponse, tags=["bom"])
async def get_bom(
    bom_revision_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("bom:read"))],
) -> BomDetailResponse:
    bom = await _bom_or_404(session, bom_revision_id)
    lines = await repo.list_bom_lines(session, bom.id)
    base = BomRevisionResponse.of(bom)
    return BomDetailResponse(
        **base.model_dump(), lines=[BomLineResponse.of(line, catalog) for line, catalog in lines]
    )


@router.post(
    "/api/v1/boms/{bom_revision_id}/lines", response_model=BomLineResponse, status_code=201, tags=["bom"]
)
async def add_bom_line(
    bom_revision_id: uuid.UUID,
    payload: BomLineCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("bom:write"))],
) -> BomLineResponse:
    bom = await _bom_or_404(session, bom_revision_id)
    line = await service.add_bom_line(
        session,
        bom=bom,
        part_number_id=payload.part_number_id,
        position=payload.position,
        quantity=payload.quantity,
        actor=actor_id(claims),
        is_serialized=payload.is_serialized,
    )
    catalog = await repo.get_part_number(session, line.part_number_id)
    if catalog is None:  # pragma: no cover
        raise NotFoundError("Part number not found")
    return BomLineResponse.of(line, catalog)


@router.post(
    "/api/v1/boms/{bom_revision_id}/validate", response_model=BomValidationResponse, tags=["bom"]
)
async def validate_bom(
    bom_revision_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("bom:read"))],
) -> BomValidationResponse:
    bom = await _bom_or_404(session, bom_revision_id)
    errors = await service.validate_bom(session, bom)
    line_count = await repo.count_bom_lines(session, bom.id)
    return BomValidationResponse(
        bom_revision_id=bom.id, valid=not errors, line_count=line_count, errors=errors
    )


@router.post("/api/v1/boms/{bom_revision_id}/release", response_model=BomRevisionResponse, tags=["bom"])
async def release_bom(
    bom_revision_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("bom:write"))],
) -> BomRevisionResponse:
    bom = await _bom_or_404(session, bom_revision_id)
    bom = await service.release_bom(session, bom=bom, actor=actor_id(claims))
    return BomRevisionResponse.of(bom)


# --- installation / genealogy ---------------------------------------------


@router.post("/api/v1/inventory/install", response_model=InstallationResponse, status_code=201, tags=["genealogy"])
async def install_part(
    payload: InstallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("part:write"))],
) -> InstallationResponse:
    installation = await service.install_part(
        session,
        part_id=payload.part_id,
        vehicle_id=payload.vehicle_id,
        actor=actor_id(claims),
        notes=payload.notes,
    )
    return InstallationResponse.of(installation)


@router.post("/api/v1/inventory/remove", response_model=InstallationResponse, tags=["genealogy"])
async def remove_part(
    payload: RemoveRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[InventoryService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("part:write"))],
) -> InstallationResponse:
    installation = await service.remove_part(
        session, part_id=payload.part_id, actor=actor_id(claims), notes=payload.notes
    )
    return InstallationResponse.of(installation)


@router.get(
    "/api/v1/inventory/vehicles/{vehicle_id}/parts",
    response_model=list[VehiclePartResponse],
    tags=["genealogy"],
)
async def vehicle_parts(
    vehicle_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:read"))],
    include_history: Annotated[bool, Query()] = False,
) -> list[VehiclePartResponse]:
    rows = await repo.vehicle_parts(session, vehicle_id, include_history=include_history)
    return [
        VehiclePartResponse(
            lot_id=part.lot_id,
            part_number_id=part.part_number_id,
            installation_id=installation.id,
            part_id=part.id,
            serial_number=part.serial_number,
            part_number=catalog.part_number,
            name=catalog.name,
            installed_at=installation.installed_at,
            removed_at=installation.removed_at,
        )
        for installation, part, catalog in rows
    ]


@router.get(
    "/api/v1/parts/{part_id}/vehicles", response_model=list[PartVehicleResponse], tags=["genealogy"]
)
async def part_vehicles(
    part_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:read"))],
) -> list[PartVehicleResponse]:
    if await repo.get_part(session, part_id) is None:
        raise NotFoundError("Part not found")
    installations = await repo.part_installations(session, part_id)
    return [
        PartVehicleResponse(
            vehicle_id=i.vehicle_id,
            installation_id=i.id,
            installed_at=i.installed_at,
            removed_at=i.removed_at,
        )
        for i in installations
    ]


@router.get(
    "/api/v1/inventory/parts/{part_id}/genealogy",
    response_model=list[PartVehicleResponse],
    tags=["genealogy"],
)
async def part_genealogy(
    part_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("part:read"))],
) -> list[PartVehicleResponse]:
    if await repo.get_part(session, part_id) is None:
        raise NotFoundError("Part not found")
    installations = await repo.part_installations(session, part_id)
    return [
        PartVehicleResponse(
            vehicle_id=i.vehicle_id,
            installation_id=i.id,
            installed_at=i.installed_at,
            removed_at=i.removed_at,
        )
        for i in installations
    ]