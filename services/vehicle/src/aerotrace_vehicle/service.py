"""Vehicle business logic: CRUD plus transactional-outbox event emission."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_events import Domain, new_event, topic_for
from aerotrace_shared.errors import ConflictError
from aerotrace_shared.outbox import add_event

from . import repository as repo
from .models import ConfigurationRevision, ConfigurationSnapshot, Vehicle
from .settings import VehicleSettings


class VehicleService:
    """Vehicle operations; every write emits a versioned event through the outbox."""

    def __init__(self, settings: VehicleSettings) -> None:
        self._settings = settings

    def _stage(
        self, session: AsyncSession, *, event_type: str, payload: dict[str, Any], partition_key: str
    ) -> None:
        envelope = new_event(
            event_type=event_type, producer=self._settings.service_name, payload=payload
        )
        add_event(
            session, envelope, topic=topic_for(Domain.VEHICLE), partition_key=partition_key
        )

    async def create_vehicle(
        self,
        session: AsyncSession,
        *,
        serial_number: str,
        model: str,
        firmware_version: str,
        status: str,
        actor_id: uuid.UUID | None,
    ) -> Vehicle:
        if await repo.get_by_serial(session, serial_number) is not None:
            raise ValueError("serial_exists")
        vehicle = await repo.create(
            session,
            serial_number=serial_number,
            model=model,
            firmware_version=firmware_version,
            status=status,
            created_by=actor_id,
        )
        self._stage(
            session,
            event_type="vehicle.created",
            payload={
                "vehicle_id": str(vehicle.id),
                "serial_number": vehicle.serial_number,
                "model": vehicle.model,
                "firmware_version": vehicle.firmware_version or "unset",
                "status": vehicle.status,
                "created_by": str(actor_id) if actor_id else None,
                "created_at": datetime.now(UTC).isoformat(),
            },
            partition_key=str(vehicle.id),
        )
        await session.commit()
        await session.refresh(vehicle)
        return vehicle

    async def update_vehicle(
        self,
        session: AsyncSession,
        *,
        vehicle: Vehicle,
        changes: dict[str, Any],
        actor_id: uuid.UUID | None,
    ) -> Vehicle:
        before: dict[str, Any] = {}
        after: dict[str, Any] = {}
        for field, value in changes.items():
            current = getattr(vehicle, field)
            if current != value:
                before[field] = current
                after[field] = value
                setattr(vehicle, field, value)
        if not before:
            return vehicle
        self._stage(
            session,
            event_type="vehicle.updated",
            payload={
                "vehicle_id": str(vehicle.id),
                "serial_number": vehicle.serial_number,
                "changed_fields": sorted(before.keys()),
                "status": vehicle.status,
                "updated_by": str(actor_id) if actor_id else None,
                "updated_at": datetime.now(UTC).isoformat(),
                "before": before,
                "after": after,
            },
            partition_key=str(vehicle.id),
        )
        await session.commit()
        await session.refresh(vehicle)
        return vehicle

    async def delete_vehicle(self, session: AsyncSession, *, vehicle: Vehicle) -> None:
        # Immutable configuration history must not be destroyed by deleting the airframe.
        await session.refresh(vehicle, with_for_update=True)
        if await repo.count_configuration_history(session, vehicle.id) > 0:
            raise ConflictError(
                "Vehicle has configuration history (revisions/snapshots) and cannot be deleted"
            )
        await session.delete(vehicle)
        await session.commit()


class ConfigurationService:
    """Configuration revisions and immutable, hashed snapshots."""

    def __init__(self, settings: VehicleSettings) -> None:
        self._settings = settings

    def _stage(
        self, session: AsyncSession, *, event_type: str, payload: dict[str, Any], key: str
    ) -> None:
        envelope = new_event(
            event_type=event_type, producer=self._settings.service_name, payload=payload
        )
        add_event(session, envelope, topic=topic_for(Domain.VEHICLE), partition_key=key)

    @staticmethod
    def snapshot_hash(
        *,
        vehicle_id: uuid.UUID,
        revision_number: int,
        firmware_version: str,
        autopilot_config: dict[str, Any],
        payload_config: dict[str, Any],
        bom_revision_id: uuid.UUID | None,
    ) -> str:
        """Deterministic SHA-256 over the canonical configuration content."""
        canonical = {
            "vehicle_id": str(vehicle_id),
            "revision_number": revision_number,
            "firmware_version": firmware_version,
            "autopilot_config": autopilot_config,
            "payload_config": payload_config,
            "bom_revision_id": str(bom_revision_id) if bom_revision_id else None,
        }
        blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    async def create_revision(
        self,
        session: AsyncSession,
        *,
        vehicle: Vehicle,
        firmware_version: str,
        autopilot_config: dict[str, Any],
        payload_config: dict[str, Any],
        bom_revision_id: uuid.UUID | None,
        notes: str,
        actor: uuid.UUID | None,
    ) -> ConfigurationRevision:
        await session.refresh(vehicle, with_for_update=True)
        revision_number = await repo.next_revision_number(session, vehicle.id)
        revision = await repo.create_configuration(
            session,
            vehicle_id=vehicle.id,
            revision_number=revision_number,
            firmware_version=firmware_version,
            autopilot_config=autopilot_config,
            payload_config=payload_config,
            bom_revision_id=bom_revision_id,
            notes=notes,
            actor=actor,
        )
        self._stage(
            session,
            event_type="configuration.revision.created",
            payload={
                "configuration_id": str(revision.id),
                "vehicle_id": str(vehicle.id),
                "revision_number": revision.revision_number,
                "firmware_version": revision.firmware_version or "unset",
                "bom_revision_id": str(bom_revision_id) if bom_revision_id else None,
                "created_by": str(actor) if actor else None,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(revision.id),
        )
        await session.commit()
        await session.refresh(revision)
        return revision

    async def update_revision(
        self,
        session: AsyncSession,
        *,
        revision: ConfigurationRevision,
        changes: dict[str, Any],
        actor: uuid.UUID | None = None,
    ) -> ConfigurationRevision:
        await session.refresh(revision, with_for_update=True)
        if revision.status != "DRAFT":
            raise ConflictError("Only DRAFT configuration revisions can be edited")
        for field, value in changes.items():
            setattr(revision, field, value)
        if session.is_modified(revision):
            self._stage(
                session,
                event_type="configuration.revision.updated",
                payload={
                    "configuration_id": str(revision.id),
                    "vehicle_id": str(revision.vehicle_id),
                    "updated_by": str(actor) if actor else None,
                    "updated_at": datetime.now(UTC).isoformat(),
                },
                key=str(revision.id),
            )
        await session.commit()
        await session.refresh(revision)
        return revision

    async def freeze(
        self,
        session: AsyncSession,
        *,
        revision: ConfigurationRevision,
        actor: uuid.UUID | None,
    ) -> ConfigurationSnapshot:
        await session.refresh(revision, with_for_update=True)
        if revision.status != "DRAFT":
            raise ConflictError("Only DRAFT configuration revisions can be frozen")
        digest = self.snapshot_hash(
            vehicle_id=revision.vehicle_id,
            revision_number=revision.revision_number,
            firmware_version=revision.firmware_version,
            autopilot_config=revision.autopilot_config,
            payload_config=revision.payload_config,
            bom_revision_id=revision.bom_revision_id,
        )
        snapshot = await repo.create_snapshot(
            session,
            vehicle_id=revision.vehicle_id,
            configuration_id=revision.id,
            revision_number=revision.revision_number,
            firmware_version=revision.firmware_version,
            autopilot_config=revision.autopilot_config,
            payload_config=revision.payload_config,
            bom_revision_id=revision.bom_revision_id,
            snapshot_hash=digest,
            actor=actor,
        )
        revision.status = "FROZEN"
        self._stage(
            session,
            event_type="configuration.snapshot.created",
            payload={
                "snapshot_id": str(snapshot.id),
                "configuration_id": str(revision.id),
                "vehicle_id": str(revision.vehicle_id),
                "revision_number": revision.revision_number,
                "snapshot_hash": digest,
                "bom_revision_id": str(revision.bom_revision_id)
                if revision.bom_revision_id
                else None,
                "created_by": str(actor) if actor else None,
                "created_at": datetime.now(UTC).isoformat(),
            },
            key=str(snapshot.id),
        )
        await session.commit()
        await session.refresh(snapshot)
        return snapshot
