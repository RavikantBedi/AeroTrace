# AeroTrace — Data Model (Phases 0 and 1)

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#runtime-and-data) and [verified results](STATUS.md). The foundation notes below document earlier scope.

One Postgres cluster, one logical database per service (ADR-0005). No service reads another service's
tables.

## `identity_db`

| Table | Purpose |
|---|---|
| `users` | id, email (unique), full_name, hashed_password (Argon2), is_active, is_superuser, last_login_at, timestamps |
| `roles` | id, name (unique), description |
| `user_roles` | user_id, role_id (unique pair) |
| `refresh_tokens` | id, user_id, token_hash (unique), expires_at, revoked_at, replaced_by_hash |
| `service_clients` | client_id (unique), hashed_secret, roles (JSON), is_active |
| `outbox_events` | pending/published domain events (shared outbox table) |

## `vehicle_db`

| Table | Purpose |
|---|---|
| `vehicles` | id, serial_number (unique), model, firmware_version, status, created_by, timestamps |
| `configuration_revisions` | id, vehicle_id, revision_number (unique per vehicle), firmware_version, autopilot_config (JSON), payload_config (JSON), bom_revision_id (opaque inventory ref), status (DRAFT/FROZEN/SUPERSEDED), notes, created_by, timestamps |
| `configuration_snapshots` | immutable freeze: id, vehicle_id, configuration_id, revision_number, firmware_version, autopilot_config, payload_config, bom_revision_id, snapshot_hash (SHA-256, unique), created_by, created_at |
| `outbox_events` | transactional outbox |

## `inventory_db`

Owned by the inventory service. `vehicle_id` is an opaque reference (no cross-service FK).

| Table | Purpose |
|---|---|
| `suppliers` | id, code (unique), name, contact_email |
| `part_numbers` | id, part_number (unique), name, category, description, unit |
| `part_lots` | id, part_number_id, lot_number (unique per part number), supplier_id, manufactured_at |
| `parts` | id, part_number_id, serial_number (unique), lot_id, status (IN_STOCK/INSTALLED/RETIRED/SCRAPPED), created_by, timestamps |
| `bom_revisions` | id, assembly_part_number_id, revision_code (unique per assembly), status (DRAFT/RELEASED/OBSOLETE), description, released_at |
| `bom_lines` | id, bom_revision_id, part_number_id, position (unique per BOM), quantity, is_serialized |
| `part_installations` | append-only genealogy edge: id, part_id, vehicle_id (opaque), installed_at, removed_at, installed_by, removed_by, notes. Partial unique index: one active (`removed_at IS NULL`) install per part |
| `outbox_events` | transactional outbox |

## `audit_db`

| Table | Purpose |
|---|---|
| `audit_events` | append-only: source_event_id (unique), source_event_type, action, resource_type, resource_id, actor_id, actor_email, correlation_id, ip_address, payload (JSON), occurred_at |
| `processed_events` | idempotency: event_id (unique), event_type, topic, partition, offset, handler, processed_at |

## Conventions

- UUID primary keys; `created_at`/`updated_at` (timezone-aware) where applicable.
- JSONB on PostgreSQL, plain JSON under SQLite (tests).
- Schema managed by Alembic (`services/<svc>/migrations/`). `AUTO_CREATE_SCHEMA` is a dev convenience
  (ADR-0019).