"""Vehicle HTTP surface (``/api/v1/vehicles``)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.db import clamp_pagination
from aerotrace_shared.errors import ConflictError, NotFoundError
from aerotrace_shared.security import AccessTokenClaims, require_permissions

from . import repository as repo
from .models import ConfigurationRevision, ConfigurationSnapshot, Vehicle
from .service import ConfigurationService, VehicleService

router = APIRouter(prefix="/api/v1/vehicles", tags=["vehicles"])

Status = Literal["ACTIVE", "MAINTENANCE", "GROUNDED", "RETIRED"]


# --- dependencies ----------------------------------------------------------


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_service(request: Request) -> VehicleService:
    return request.app.state.vehicle_service


def get_configuration_service(request: Request) -> ConfigurationService:
    return request.app.state.configuration_service


def actor_id(claims: AccessTokenClaims) -> uuid.UUID | None:
    try:
        return uuid.UUID(claims.sub)
    except ValueError:
        return None


# --- schemas ---------------------------------------------------------------


class VehicleCreate(BaseModel):
    serial_number: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=80)
    firmware_version: str = Field(default="", max_length=40)
    status: Status = "ACTIVE"


class VehicleUpdate(BaseModel):
    model: str | None = Field(default=None, min_length=1, max_length=80)
    firmware_version: str | None = Field(default=None, max_length=40)
    status: Status | None = None


class VehicleResponse(BaseModel):
    id: uuid.UUID
    serial_number: str
    model: str
    firmware_version: str
    status: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, vehicle: Vehicle) -> VehicleResponse:
        return cls(
            id=vehicle.id,
            serial_number=vehicle.serial_number,
            model=vehicle.model,
            firmware_version=vehicle.firmware_version,
            status=vehicle.status,
            created_at=vehicle.created_at,
            updated_at=vehicle.updated_at,
        )


class VehiclePage(BaseModel):
    items: list[VehicleResponse]
    total: int
    limit: int
    offset: int


# --- routes ----------------------------------------------------------------


@router.post("", response_model=VehicleResponse, status_code=201)
async def create_vehicle(
    payload: VehicleCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[VehicleService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:write"))],
) -> VehicleResponse:
    try:
        vehicle = await service.create_vehicle(
            session,
            serial_number=payload.serial_number,
            model=payload.model,
            firmware_version=payload.firmware_version,
            status=payload.status,
            actor_id=actor_id(claims),
        )
    except ValueError as exc:
        raise ConflictError("A vehicle with that serial number already exists") from exc
    return VehicleResponse.from_model(vehicle)


@router.get("", response_model=VehiclePage)
async def list_vehicles(
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:read"))],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=80)] = None,
) -> VehiclePage:
    safe_limit, safe_offset = clamp_pagination(limit, offset)
    vehicles, total = await repo.list_vehicles(
        session, limit=safe_limit, offset=safe_offset, status=status, search=search
    )
    return VehiclePage(
        items=[VehicleResponse.from_model(v) for v in vehicles],
        total=total,
        limit=safe_limit,
        offset=safe_offset,
    )


@router.get("/{vehicle_id}", response_model=VehicleResponse)
async def get_vehicle(
    vehicle_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:read"))],
) -> VehicleResponse:
    vehicle = await repo.get_by_id(session, vehicle_id)
    if vehicle is None:
        raise NotFoundError("Vehicle not found")
    return VehicleResponse.from_model(vehicle)


@router.patch("/{vehicle_id}", response_model=VehicleResponse)
async def update_vehicle(
    vehicle_id: uuid.UUID,
    payload: VehicleUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[VehicleService, Depends(get_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:write"))],
) -> VehicleResponse:
    vehicle = await repo.get_by_id(session, vehicle_id)
    if vehicle is None:
        raise NotFoundError("Vehicle not found")
    changes: dict[str, Any] = {
        field: value
        for field, value in payload.model_dump(exclude_none=True).items()
    }
    vehicle = await service.update_vehicle(
        session, vehicle=vehicle, changes=changes, actor_id=actor_id(claims)
    )
    return VehicleResponse.from_model(vehicle)


@router.delete("/{vehicle_id}", status_code=204)
async def delete_vehicle(
    vehicle_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[VehicleService, Depends(get_service)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:write"))],
) -> None:
    vehicle = await repo.get_by_id(session, vehicle_id)
    if vehicle is None:
        raise NotFoundError("Vehicle not found")
    await service.delete_vehicle(session, vehicle=vehicle)


# --- configuration revisions and immutable snapshots -----------------------

config_router = APIRouter(tags=["configurations"])


class ConfigurationCreate(BaseModel):
    firmware_version: str = Field(min_length=1, max_length=40)
    autopilot_config: dict[str, Any] = Field(default_factory=dict)
    payload_config: dict[str, Any] = Field(default_factory=dict)
    bom_revision_id: uuid.UUID | None = None
    notes: str = Field(default="", max_length=500)


class ConfigurationUpdate(BaseModel):
    firmware_version: str | None = Field(default=None, min_length=1, max_length=40)
    autopilot_config: dict[str, Any] | None = None
    payload_config: dict[str, Any] | None = None
    bom_revision_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=500)


class ConfigurationResponse(BaseModel):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    revision_number: int
    firmware_version: str
    autopilot_config: dict[str, Any]
    payload_config: dict[str, Any]
    bom_revision_id: uuid.UUID | None
    status: str
    notes: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, revision: ConfigurationRevision) -> ConfigurationResponse:
        return cls(
            id=revision.id,
            vehicle_id=revision.vehicle_id,
            revision_number=revision.revision_number,
            firmware_version=revision.firmware_version,
            autopilot_config=revision.autopilot_config,
            payload_config=revision.payload_config,
            bom_revision_id=revision.bom_revision_id,
            status=revision.status,
            notes=revision.notes,
            created_at=revision.created_at,
            updated_at=revision.updated_at,
        )


class SnapshotResponse(BaseModel):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    configuration_id: uuid.UUID
    revision_number: int
    firmware_version: str
    autopilot_config: dict[str, Any]
    payload_config: dict[str, Any]
    bom_revision_id: uuid.UUID | None
    snapshot_hash: str
    created_at: datetime

    @classmethod
    def of(cls, snapshot: ConfigurationSnapshot) -> SnapshotResponse:
        return cls(
            id=snapshot.id,
            vehicle_id=snapshot.vehicle_id,
            configuration_id=snapshot.configuration_id,
            revision_number=snapshot.revision_number,
            firmware_version=snapshot.firmware_version,
            autopilot_config=snapshot.autopilot_config,
            payload_config=snapshot.payload_config,
            bom_revision_id=snapshot.bom_revision_id,
            snapshot_hash=snapshot.snapshot_hash,
            created_at=snapshot.created_at,
        )


@config_router.post(
    "/api/v1/vehicles/{vehicle_id}/configurations",
    response_model=ConfigurationResponse,
    status_code=201,
)
async def create_configuration(
    vehicle_id: uuid.UUID,
    payload: ConfigurationCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[ConfigurationService, Depends(get_configuration_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:write"))],
) -> ConfigurationResponse:
    vehicle = await repo.get_by_id(session, vehicle_id)
    if vehicle is None:
        raise NotFoundError("Vehicle not found")
    revision = await service.create_revision(
        session,
        vehicle=vehicle,
        firmware_version=payload.firmware_version,
        autopilot_config=payload.autopilot_config,
        payload_config=payload.payload_config,
        bom_revision_id=payload.bom_revision_id,
        notes=payload.notes,
        actor=actor_id(claims),
    )
    return ConfigurationResponse.of(revision)


@config_router.get(
    "/api/v1/vehicles/{vehicle_id}/configurations", response_model=list[ConfigurationResponse]
)
async def list_configurations(
    vehicle_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:read"))],
) -> list[ConfigurationResponse]:
    if await repo.get_by_id(session, vehicle_id) is None:
        raise NotFoundError("Vehicle not found")
    return [ConfigurationResponse.of(r) for r in await repo.list_configurations(session, vehicle_id)]


@config_router.get("/api/v1/configurations/{configuration_id}", response_model=ConfigurationResponse)
async def get_configuration(
    configuration_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:read"))],
) -> ConfigurationResponse:
    revision = await repo.get_configuration(session, configuration_id)
    if revision is None:
        raise NotFoundError("Configuration revision not found")
    return ConfigurationResponse.of(revision)


@config_router.patch("/api/v1/configurations/{configuration_id}", response_model=ConfigurationResponse)
async def update_configuration(
    configuration_id: uuid.UUID,
    payload: ConfigurationUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[ConfigurationService, Depends(get_configuration_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:write"))],
) -> ConfigurationResponse:
    revision = await repo.get_configuration(session, configuration_id)
    if revision is None:
        raise NotFoundError("Configuration revision not found")
    changes = payload.model_dump(exclude_none=True)
    if "bom_revision_id" in payload.model_fields_set:
        changes["bom_revision_id"] = payload.bom_revision_id
    revision = await service.update_revision(
        session, revision=revision, changes=changes, actor=actor_id(claims)
    )
    return ConfigurationResponse.of(revision)


@config_router.post(
    "/api/v1/configurations/{configuration_id}/snapshot",
    response_model=SnapshotResponse,
    status_code=201,
)
async def freeze_configuration(
    configuration_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    service: Annotated[ConfigurationService, Depends(get_configuration_service)],
    claims: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:write"))],
) -> SnapshotResponse:
    revision = await repo.get_configuration(session, configuration_id)
    if revision is None:
        raise NotFoundError("Configuration revision not found")
    snapshot = await service.freeze(session, revision=revision, actor=actor_id(claims))
    return SnapshotResponse.of(snapshot)


@config_router.get(
    "/api/v1/vehicles/{vehicle_id}/configuration-snapshots", response_model=list[SnapshotResponse]
)
async def list_snapshots(
    vehicle_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:read"))],
) -> list[SnapshotResponse]:
    if await repo.get_by_id(session, vehicle_id) is None:
        raise NotFoundError("Vehicle not found")
    return [SnapshotResponse.of(s) for s in await repo.list_snapshots(session, vehicle_id)]


@config_router.get(
    "/api/v1/configuration-snapshots/{snapshot_id}", response_model=SnapshotResponse
)
async def get_snapshot(
    snapshot_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("vehicle:read"))],
) -> SnapshotResponse:
    snapshot = await repo.get_snapshot(session, snapshot_id)
    if snapshot is None:
        raise NotFoundError("Configuration snapshot not found")
    return SnapshotResponse.of(snapshot)
