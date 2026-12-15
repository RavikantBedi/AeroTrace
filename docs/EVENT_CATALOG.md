# AeroTrace — Event Catalog (Phases 0 and 1)

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#runtime-and-data) and [verified results](STATUS.md). The foundation notes below document earlier scope.

Cross-service business propagation happens only through the event backbone. Every message is an
`EventEnvelope`.

## Envelope

```json
{
  "event_id": "uuid",
  "event_type": "vehicle.created",
  "event_version": 1,
  "timestamp": "2026-12-14T07:26:35Z",
  "producer": "vehicle",
  "correlation_id": "uuid-or-null",
  "causation_id": "uuid-or-null",
  "payload": {}
}
```

Serialized as compact, sorted JSON. Consumers validate `(event_type, event_version)` against the
registry; an unknown pair is routed to the DLQ.

## Topics

Convention: `<prefix>.<domain>.events.v<major>` with a matching `<topic>.dlq` (ADR-0008).

| Domain | Topic |
|---|---|
| identity | `aerotrace.identity.events.v1` |
| vehicle | `aerotrace.vehicle.events.v1` |
| inventory | `aerotrace.inventory.events.v1` |
| audit | `aerotrace.audit.events.v1` (reserved; audit is a sink in Phase 0) |

## Registered events (v1)

| event_type | producer | required payload |
|---|---|---|
| `identity.user.created` | identity | user_id, email, full_name, role, created_at |
| `identity.user.login_succeeded` | identity | user_id, email, role, login_at, ip_address? |
| `identity.user.login_failed` | identity | email_attempted, reason, failed_at, ip_address? |
| `identity.user.role_changed` | identity | user_id, previous_role, new_role, changed_at |
| `vehicle.created` | vehicle | vehicle_id, serial_number, model, firmware_version, status, created_by?, created_at |
| `vehicle.updated` | vehicle | vehicle_id, serial_number, changed_fields, status, before, after |
| `configuration.revision.created` | vehicle | configuration_id, vehicle_id, revision_number, firmware_version, bom_revision_id?, created_by?, created_at |
| `configuration.revision.updated` | vehicle | configuration_id, vehicle_id, updated_by?, updated_at |
| `configuration.snapshot.created` | vehicle | snapshot_id, configuration_id, vehicle_id, revision_number, snapshot_hash, bom_revision_id?, created_by?, created_at |
| `supplier.created` | inventory | supplier_id, code, name, created_at |
| `part_number.created` | inventory | part_number_id, part_number, name, created_at |
| `lot.created` | inventory | lot_id, part_number_id, lot_number, supplier_id?, created_at |
| `part.created` | inventory | part_id, part_number_id, serial_number, status, lot_id?, created_by?, created_at |
| `part.installed` | inventory | part_id, vehicle_id, installation_id, installed_by?, installed_at |
| `part.removed` | inventory | part_id, vehicle_id, installation_id, removed_by?, removed_at |
| `bom.line.added` | inventory | bom_revision_id, line_id, part_number_id, quantity, created_by?, created_at |
| `bom.revision.created` | inventory | bom_revision_id, assembly_part_number_id, revision_code, status, created_at |
| `bom.revision.released` | inventory | bom_revision_id, assembly_part_number_id, revision_code, line_count, released_at |
| `audit.event.recorded` | audit | audit_event_id, source_event_type, action, resource_type, ... |

Payload models live in `packages/event-schemas/src/aerotrace_events/payloads/`. Internal event email
fields are plain strings (ADR-0015).

## Delivery semantics

- Produced via the **transactional outbox** (the event is committed in the same DB transaction as the
  business change).
- Consumers are **idempotent**: they record `event_id` in `processed_events` within the effect
  transaction, so at-least-once delivery produces exactly-once effects.
- Retries use bounded exponential backoff; exhausted/unknown messages go to `<topic>.dlq`.
  If publication exhausts its retries, the consumer stops with the batch uncommitted.
  Audit readiness then fails. Restore broker access and restart Audit to resume delivery.