/**
 * AeroTrace versioned event envelope.
 *
 * Mirrors the contract in `packages/event-schemas` (Phase 0): every domain event
 * published through the transactional outbox carries the same envelope before a
 * typed, versioned payload. The web UI consumes audit projections of these
 * events; future tooling (contract tests, replay scripts, generated docs) can
 * share this type directly.
 */

export const EVENT_ENVELOPE_VERSION = 1

export interface EventEnvelope<TPayload = Record<string, unknown>> {
  /** Globally unique event id (idempotency key for consumers). */
  event_id: string
  /** Dotted event name, e.g. `vehicle.created`. */
  event_type: string
  /** Payload contract version for this event type. */
  event_version: number
  /** ISO-8601 timestamp of when the fact occurred. */
  occurred_at: string
  /** Originating service, e.g. `vehicle-service`. */
  producer: string
  /** Correlation id propagated across the request/event chain. */
  correlation_id: string
  /** W3C trace id when OpenTelemetry is enabled. */
  trace_id?: string | null
  /** Typed, versioned payload. */
  payload: TPayload
}

/** Audit projection of an event as exposed by the audit service. */
export interface AuditRecord<TPayload = Record<string, unknown>> extends EventEnvelope<TPayload> {
  /** Audit service primary key (may differ from `event_id`). */
  id: string
  /** ISO-8601 timestamp of when the audit service received the event. */
  received_at: string
  actor_id: string | null
  actor_email: string | null
  /** Human-readable verb, e.g. `created`, `updated`. */
  action: string
  resource_type: string
  resource_id: string | null
  severity: string
}
