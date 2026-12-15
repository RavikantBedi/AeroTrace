/**
 * AeroTrace shared API contracts (Phase 0).
 *
 * These types mirror the public API contract served by the gateway at `/api/v1`
 * and by the identity service (`/oauth2/token`, `/.well-known/*`). They are the
 * single source of truth for the web UI. Keep this file dependency-free.
 */

/* ------------------------------------------------------------------------- */
/* Enumerations                                                               */
/* ------------------------------------------------------------------------- */

export const ROLES = [
  'ADMIN',
  'ENGINEER',
  'TEST_ENGINEER',
  'PILOT',
  'PRODUCTION',
  'QUALITY',
  'MANAGER',
  'ANALYST',
  'VIEWER',
] as const

export type Role = (typeof ROLES)[number]

export const VEHICLE_STATUSES = ['ACTIVE', 'MAINTENANCE', 'GROUNDED', 'RETIRED'] as const

export type VehicleStatus = (typeof VEHICLE_STATUSES)[number]

export const API_ERROR_CODES = [
  'UNAUTHORIZED',
  'FORBIDDEN',
  'NOT_FOUND',
  'VALIDATION_ERROR',
  'RATE_LIMITED',
  'UPSTREAM_UNAVAILABLE',
  'INTERNAL',
] as const

export type ApiErrorCode = (typeof API_ERROR_CODES)[number]

/* ------------------------------------------------------------------------- */
/* Envelopes                                                                  */
/* ------------------------------------------------------------------------- */

/**
 * Error body returned for every non-2xx response:
 * `{"error":{"code","message","request_id"}}`.
 */
export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    request_id: string
  }
}

/** Offset pagination parameters. `limit` is capped at 100 by the API. */
export interface PaginationParams {
  limit?: number
  offset?: number
}

/** Standard paginated list response: `{items:[...], total:number, limit, offset}`. */
export interface Paginated<TItem> {
  items: TItem[]
  total: number
  limit?: number
  offset?: number
}

export const DEFAULT_PAGE_SIZE = 20
export const MAX_PAGE_SIZE = 100

/* ------------------------------------------------------------------------- */
/* Authentication & identity                                                  */
/* ------------------------------------------------------------------------- */

export interface LoginRequest {
  email: string
  password: string
}

/** Response of `POST /api/v1/auth/login` and `POST /oauth2/token`. */
export interface TokenResponse {
  access_token: string
  refresh_token?: string | null
  token_type: 'bearer'
  expires_in: number
  scope?: string
}

export interface RefreshRequest {
  refresh_token: string
}

export interface LogoutRequest {
  refresh_token: string
}

/** `GET /api/v1/auth/me` — the session identity for the current access token. */
export interface MeResponse {
  user_id: string
  email: string | null
  roles: string[]
  permissions: string[]
  expires_at: number
}

/** `GET /api/v1/users` (ADMIN only). */
export interface UserSummary {
  id: string
  email: string
  full_name: string
  roles: string[]
  is_active: boolean
}

export type UserListResponse = Paginated<UserSummary>

/* ------------------------------------------------------------------------- */
/* Vehicles                                                                   */
/* ------------------------------------------------------------------------- */

export interface Vehicle {
  id: string
  serial_number: string
  model: string
  firmware_version: string
  status: VehicleStatus
  created_at: string
  updated_at: string
}

export interface VehicleListParams extends PaginationParams {
  status?: VehicleStatus
  search?: string
}

export type VehicleListResponse = Paginated<Vehicle>

export interface CreateVehicleRequest {
  serial_number: string
  model: string
  firmware_version?: string
  status?: VehicleStatus
}

/** `PATCH /api/v1/vehicles/{id}` accepts a partial body (serial number is immutable). */
export type UpdateVehicleRequest = Partial<Omit<CreateVehicleRequest, 'serial_number'>>

/* ------------------------------------------------------------------------- */
/* Audit trail                                                                */
/* ------------------------------------------------------------------------- */

export interface AuditEvent {
  id: string
  source_event_id: string
  source_event_type: string
  action: string
  resource_type: string
  resource_id: string | null
  actor_id: string | null
  actor_email: string | null
  correlation_id: string | null
  occurred_at: string
}

export interface AuditListParams extends PaginationParams {
  event_type?: string
  actor_email?: string
  /** ISO-8601 timestamp lower bound (inclusive). */
  from?: string
  /** ISO-8601 timestamp upper bound (inclusive). */
  to?: string
}

export type AuditListResponse = Paginated<AuditEvent>

/* ------------------------------------------------------------------------- */
/* System                                                                     */
/* ------------------------------------------------------------------------- */

export interface SystemHealth {
  status: 'ok' | 'degraded'
  services: Record<string, string>
}

export interface SystemInfo {
  service: string
  version: string
  environment: string
  otel_enabled: boolean
  kafka_enabled: boolean
  demo_data_label: string
}

/* ------------------------------------------------------------------------- */
/* RBAC reference model (documentation of the Phase 0 gateway policy)         */
/* ------------------------------------------------------------------------- */

/**
 * Static reference description of the Phase 0 RBAC model. This documents the
 * server-enforced policy; it is NOT a runtime permission source. Live
 * permissions always come from the token / `GET /auth/me`.
 */
export interface RbacCapability {
  id: string
  label: string
  description: string
  roles: readonly Role[]
}

export const RBAC_CAPABILITIES: readonly RbacCapability[] = [
  {
    id: 'users.read',
    label: 'Read users',
    description: 'List platform users and their roles (`GET /users`).',
    roles: ['ADMIN'],
  },
  {
    id: 'vehicles.read',
    label: 'Read vehicles',
    description: 'View the vehicle registry and vehicle detail (`GET /vehicles`).',
    roles: ROLES,
  },
  {
    id: 'vehicles.write',
    label: 'Write vehicles',
    description: 'Register and update vehicles (`POST`/`PATCH /vehicles`).',
    roles: ['ADMIN', 'ENGINEER', 'PRODUCTION'],
  },
  {
    id: 'audit.read',
    label: 'Read audit trail',
    description: 'Query the append-only audit event log (`GET /audit/events`).',
    roles: ['ADMIN', 'QUALITY', 'MANAGER', 'ANALYST'],
  },
  {
    id: 'system.read',
    label: 'Read system status',
    description: 'View service health and environment metadata (`GET /system/*`).',
    roles: ROLES,
  },
] as const

/* ------------------------------------------------------------------------- */
/* Phase 1 — Inventory / Part Genealogy                                      */
/* ------------------------------------------------------------------------- */

export interface Supplier {
  id: string
  code: string
  name: string
  contact_email: string | null
}

export interface CreateSupplierRequest {
  code: string
  name: string
  contact_email?: string | null
}

export interface PartNumber {
  id: string
  part_number: string
  name: string
  category: string
  unit: string
}

export interface CreatePartNumberRequest {
  part_number: string
  name: string
  category?: string
  description?: string
  unit?: string
}

export type PartNumberListResponse = Paginated<PartNumber>

export const PART_STATUSES = ['IN_STOCK', 'INSTALLED', 'RETIRED', 'SCRAPPED'] as const
export type PartStatus = (typeof PART_STATUSES)[number]

export interface Part {
  id: string
  part_number_id: string
  part_number: string
  name: string
  serial_number: string
  status: PartStatus
  lot_id: string | null
}

export interface CreatePartRequest {
  part_number_id: string
  serial_number: string
  lot_id?: string | null
}

export interface PartListParams extends PaginationParams {
  search?: string
}

export type PartListResponse = Paginated<Part>

export const BOM_STATUSES = ['DRAFT', 'RELEASED', 'OBSOLETE'] as const
export type BomStatus = (typeof BOM_STATUSES)[number]

export interface BomRevision {
  id: string
  assembly_part_number_id: string
  revision_code: string
  status: BomStatus
  released_at: string | null
}

export interface CreateBomRequest {
  assembly_part_number_id: string
  revision_code: string
  description?: string
}

export type BomRevisionListResponse = Paginated<BomRevision>

export interface BomLine {
  id: string
  part_number_id: string
  part_number: string
  name: string
  position: string
  quantity: number
  is_serialized: boolean
}

export interface BomDetail extends BomRevision {
  lines: BomLine[]
}

export interface CreateBomLineRequest {
  part_number_id: string
  position: string
  quantity?: number
  is_serialized?: boolean
}

export interface BomValidation {
  bom_revision_id: string
  valid: boolean
  line_count: number
  errors: string[]
}

/** Installation / genealogy records. */
export interface InstallPartRequest {
  part_id: string
  vehicle_id: string
  notes?: string
}

export interface RemovePartRequest {
  part_id: string
  notes?: string
}

export interface Installation {
  id: string
  part_id: string
  vehicle_id: string
  installed_at: string
  removed_at: string | null
}

export interface VehiclePart {
  installation_id: string
  part_id: string
  serial_number: string
  part_number: string
  name: string
  installed_at: string
  removed_at: string | null
}

export interface PartVehicle {
  vehicle_id: string
  installation_id: string
  installed_at: string
  removed_at: string | null
}

/* ------------------------------------------------------------------------- */
/* Phase 1 — Vehicle configuration revisions & immutable snapshots           */
/* ------------------------------------------------------------------------- */

export const CONFIGURATION_STATUSES = ['DRAFT', 'FROZEN', 'SUPERSEDED'] as const
export type ConfigurationStatus = (typeof CONFIGURATION_STATUSES)[number]

export interface ConfigurationRevision {
  id: string
  vehicle_id: string
  revision_number: number
  firmware_version: string
  autopilot_config: Record<string, unknown>
  payload_config: Record<string, unknown>
  bom_revision_id: string | null
  status: ConfigurationStatus
  notes: string
  created_at: string
  updated_at: string
}

export interface CreateConfigurationRequest {
  firmware_version: string
  autopilot_config?: Record<string, unknown>
  payload_config?: Record<string, unknown>
  bom_revision_id?: string | null
  notes?: string
}

export type UpdateConfigurationRequest = Partial<Omit<CreateConfigurationRequest, 'autopilot_config' | 'payload_config'>> & {
  autopilot_config?: Record<string, unknown>
  payload_config?: Record<string, unknown>
}

export interface ConfigurationSnapshot {
  id: string
  vehicle_id: string
  configuration_id: string
  revision_number: number
  firmware_version: string
  autopilot_config: Record<string, unknown>
  payload_config: Record<string, unknown>
  bom_revision_id: string | null
  snapshot_hash: string
  created_at: string
}
