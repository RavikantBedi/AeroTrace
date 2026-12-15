"""Audit event consumer: maps domain events to append-only audit rows, idempotently."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aerotrace_events import Domain, EventEnvelope, parse_payload, topic_for
from aerotrace_events.registry import ENGINEERING_EVENTS
from aerotrace_shared.idempotency import already_processed, record_processed
from aerotrace_shared.kafka import EventConsumer, EventHandler, KafkaProducer, MessageContext
from aerotrace_shared.logging import get_logger

from .models import AuditEvent
from .settings import AuditSettings

logger = get_logger("audit")

# event_type -> (action, resource_type, id-field in payload)
_EVENT_MAP: dict[str, tuple[str, str, str | None]] = {
    "identity.user.created": ("identity.user.create", "user", "user_id"),
    "identity.user.login_succeeded": ("identity.user.login", "user", "user_id"),
    "identity.user.login_failed": ("identity.user.login_failed", "user", None),
    "identity.user.role_changed": ("identity.user.role_change", "user", "user_id"),
    "vehicle.created": ("vehicle.create", "vehicle", "vehicle_id"),
    "vehicle.updated": ("vehicle.update", "vehicle", "vehicle_id"),
    # Phase 1 - configurations
    "configuration.revision.created": ("configuration.revision.create", "configuration", "configuration_id"),
    "configuration.revision.updated": ("configuration.revision.update", "configuration", "configuration_id"),
    "configuration.snapshot.created": ("configuration.snapshot.create", "configuration_snapshot", "snapshot_id"),
    # Phase 1 - inventory / part genealogy
    "supplier.created": ("supplier.create", "supplier", "supplier_id"),
    "part_number.created": ("part_number.create", "part_number", "part_number_id"),
    "lot.created": ("lot.create", "lot", "lot_id"),
    "part.created": ("part.create", "part", "part_id"),
    "part.installed": ("part.install", "part", "part_id"),
    "part.removed": ("part.remove", "part", "part_id"),
    "bom.line.added": ("bom.line.add", "bom_revision", "bom_revision_id"),
    "bom.revision.created": ("bom.revision.create", "bom_revision", "bom_revision_id"),
    "bom.revision.released": ("bom.revision.release", "bom_revision", "bom_revision_id"),
}

_ACTOR_ID_FIELDS = (
    "user_id",
    "created_by",
    "updated_by",
    "changed_by",
    "installed_by",
    "removed_by",
)
_ACTOR_EMAIL_FIELDS = ("email", "email_attempted")


def _as_uuid(value: Any) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def build_audit_event(envelope: EventEnvelope) -> AuditEvent:
    """Translate a validated domain event into an audit row (payload stays as evidence)."""
    payload = parse_payload(envelope).model_dump(mode="json")
    action, resource_type, id_field = _EVENT_MAP.get(
        envelope.event_type, (envelope.event_type, payload.get("kind", "event"), "resource_id")
    )
    actor_uuid: uuid.UUID | None = None
    for field in _ACTOR_ID_FIELDS:
        actor_uuid = _as_uuid(payload.get(field))
        if actor_uuid is not None:
            break
    actor_email: str | None = None
    for field in _ACTOR_EMAIL_FIELDS:
        if payload.get(field):
            actor_email = str(payload[field])
            break
    resource_id = str(payload[id_field]) if id_field and payload.get(id_field) else None

    return AuditEvent(
        source_event_id=envelope.event_id,
        source_event_type=envelope.event_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        actor_id=actor_uuid,
        actor_email=actor_email,
        correlation_id=envelope.correlation_id,
        ip_address=payload.get("ip_address"),
        payload=payload,
        occurred_at=envelope.timestamp,
    )


def make_handler(
    session_factory: async_sessionmaker[AsyncSession],
) -> EventHandler:
    """Return a handler that writes effect + dedupe row in one transaction."""

    async def handle(envelope: EventEnvelope, context: MessageContext) -> None:
        async with session_factory() as session:
            async with session.begin():
                if await already_processed(session, envelope.event_id):
                    logger.info(
                        "duplicate event ignored",
                        extra={"event_id": str(envelope.event_id), "event_type": envelope.event_type},
                    )
                    return
                session.add(build_audit_event(envelope))
                record_processed(
                    session,
                    envelope,
                    topic=context.topic,
                    partition=context.partition,
                    offset=context.offset,
                    handler="audit",
                )

    return handle


def build_consumer(
    settings: AuditSettings,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    dlq_producer: KafkaProducer | None = None,
) -> EventConsumer:
    """Build the audit consumer for the identity, vehicle and inventory event topics."""
    topics = [
        topic_for(Domain.IDENTITY),
        topic_for(Domain.VEHICLE),
        topic_for(Domain.INVENTORY),
        *(topic_for(domain) for domain in ENGINEERING_EVENTS),
    ]
    return EventConsumer(
        settings,
        topics=topics,
        group_id=settings.consumer_group("audit"),
        handler=make_handler(session_factory),
        dlq_producer=dlq_producer,
    )
