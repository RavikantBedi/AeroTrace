import type { AuditListParams, PaginationParams, PartListParams, VehicleListParams } from '@shared'

/**
 * TanStack Query key factory.
 *
 * Every key is derived from a stable root so mutations can invalidate a whole
 * domain (`vehicles.all`) without accidentally touching unrelated caches.
 */
export const queryKeys = {
  system: {
    all: ['system'] as const,
    info: ['system', 'info'] as const,
    health: ['system', 'health'] as const,
  },
  auth: {
    me: ['auth', 'me'] as const,
  },
  vehicles: {
    all: ['vehicles'] as const,
    list: (params: VehicleListParams) => ['vehicles', 'list', normalizeVehicleParams(params)] as const,
    detail: (id: string) => ['vehicles', 'detail', id] as const,
  },
  audit: {
    all: ['audit'] as const,
    list: (params: AuditListParams) => ['audit', 'list', normalizeAuditParams(params)] as const,
  },
  users: {
    all: ['users'] as const,
    list: (params: PaginationParams) => ['users', 'list', normalizePageParams(params)] as const,
  },
  parts: {
    all: ['parts'] as const,
    list: (params: PartListParams) =>
      [
        'parts',
        'list',
        params.limit ?? 20,
        params.offset ?? 0,
        params.search?.trim() ?? null,
      ] as const,
  },
  partNumbers: {
    all: ['part-numbers'] as const,
    list: ['part-numbers', 'list'] as const,
  },
  boms: {
    all: ['boms'] as const,
    list: ['boms', 'list'] as const,
    detail: (id: string) => ['boms', 'detail', id] as const,
  },
  configurations: {
    all: ['configurations'] as const,
    list: (vehicleId: string) => ['configurations', 'list', vehicleId] as const,
    snapshots: (vehicleId: string) => ['configurations', 'snapshots', vehicleId] as const,
  },
  genealogy: {
    vehicleParts: (vehicleId: string, includeHistory: boolean) =>
      ['genealogy', 'vehicle', vehicleId, includeHistory] as const,
    partVehicles: (partId: string) => ['genealogy', 'part', partId] as const,
  },
} as const

function normalizePageParams(params: PaginationParams): { limit: number; offset: number } {
  return {
    limit: params.limit ?? 20,
    offset: params.offset ?? 0,
  }
}

function normalizeVehicleParams(params: VehicleListParams): {
  limit: number
  offset: number
  status: string | null
  search: string | null
} {
  return {
    ...normalizePageParams(params),
    status: params.status ?? null,
    search: params.search?.trim() ? params.search.trim() : null,
  }
}

function normalizeAuditParams(params: AuditListParams): {
  limit: number
  offset: number
  event_type: string | null
  actor_email: string | null
  from: string | null
  to: string | null
} {
  return {
    ...normalizePageParams(params),
    event_type: params.event_type?.trim() ? params.event_type.trim() : null,
    actor_email: params.actor_email?.trim() ? params.actor_email.trim() : null,
    from: params.from ?? null,
    to: params.to ?? null,
  }
}
