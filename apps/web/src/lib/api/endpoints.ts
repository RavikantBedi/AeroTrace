import type {
  AuditListParams,
  AuditListResponse,
  BomDetail,
  BomRevision,
  BomRevisionListResponse,
  BomValidation,
  ConfigurationRevision,
  ConfigurationSnapshot,
  CreateBomLineRequest,
  CreateBomRequest,
  CreateConfigurationRequest,
  CreatePartNumberRequest,
  CreatePartRequest,
  CreateVehicleRequest,
  Installation,
  InstallPartRequest,
  LoginRequest,
  LogoutRequest,
  MeResponse,
  PaginationParams,
  Part,
  PartListParams,
  PartListResponse,
  PartNumber,
  PartNumberListResponse,
  PartVehicle,
  RefreshRequest,
  RemovePartRequest,
  SystemHealth,
  SystemInfo,
  TokenResponse,
  UpdateConfigurationRequest,
  UpdateVehicleRequest,
  UserListResponse,
  Vehicle,
  VehicleListParams,
  VehicleListResponse,
  VehiclePart,
} from '@shared'

import { apiRequest } from './client'

/* ------------------------------- auth ----------------------------------- */

export function loginRequest(body: LoginRequest): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    body,
    auth: false,
    timeoutMs: 15_000,
  })
}

/** Exchange a refresh token for a new (rotated) token pair. */
export function refreshTokenRequest(body: RefreshRequest): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/refresh', {
    method: 'POST',
    body,
    auth: false,
    timeoutMs: 15_000,
  })
}

export function logoutRequest(body: LogoutRequest): Promise<void> {
  return apiRequest<void>('/auth/logout', { method: 'POST', body })
}

export function fetchCurrentUser(): Promise<MeResponse> {
  return apiRequest<MeResponse>('/auth/me')
}

/* ------------------------------ vehicles --------------------------------- */

export function fetchVehicles(params: VehicleListParams = {}): Promise<VehicleListResponse> {
  return apiRequest<VehicleListResponse>('/vehicles', {
    params: {
      limit: params.limit,
      offset: params.offset,
      status: params.status,
      search: params.search,
    },
  })
}

export function fetchVehicle(id: string): Promise<Vehicle> {
  return apiRequest<Vehicle>(`/vehicles/${encodeURIComponent(id)}`)
}

export function createVehicle(body: CreateVehicleRequest): Promise<Vehicle> {
  return apiRequest<Vehicle>('/vehicles', { method: 'POST', body })
}

export function updateVehicle(id: string, body: UpdateVehicleRequest): Promise<Vehicle> {
  return apiRequest<Vehicle>(`/vehicles/${encodeURIComponent(id)}`, { method: 'PATCH', body })
}

/* -------------------------------- audit ---------------------------------- */

export function fetchAuditEvents(params: AuditListParams = {}): Promise<AuditListResponse> {
  return apiRequest<AuditListResponse>('/audit/events', {
    params: {
      limit: params.limit,
      offset: params.offset,
      event_type: params.event_type,
      actor_email: params.actor_email,
      from: params.from,
      to: params.to,
    },
  })
}

/* -------------------------------- users ---------------------------------- */

export function fetchUsers(params: PaginationParams = {}): Promise<UserListResponse> {
  return apiRequest<UserListResponse>('/users', {
    params: { limit: params.limit, offset: params.offset },
  })
}

/* -------------------------------- system --------------------------------- */

export function fetchSystemHealth(): Promise<SystemHealth> {
  return apiRequest<SystemHealth>('/system/health', { timeoutMs: 10_000 })
}

export function fetchSystemInfo(): Promise<SystemInfo> {
  return apiRequest<SystemInfo>('/system/info', { timeoutMs: 10_000 })
}

/* ------------------------------ inventory -------------------------------- */

export function fetchPartNumbers(params: PaginationParams = {}): Promise<PartNumberListResponse> {
  return apiRequest<PartNumberListResponse>('/part-numbers', {
    params: { limit: params.limit ?? 100, offset: params.offset },
  })
}

export function createPartNumber(body: CreatePartNumberRequest): Promise<PartNumber> {
  return apiRequest<PartNumber>('/part-numbers', { method: 'POST', body })
}

export function fetchParts(params: PartListParams = {}): Promise<PartListResponse> {
  return apiRequest<PartListResponse>('/parts', {
    params: { limit: params.limit, offset: params.offset, search: params.search },
  })
}

export function createPart(body: CreatePartRequest): Promise<Part> {
  return apiRequest<Part>('/parts', { method: 'POST', body })
}

export function installPart(body: InstallPartRequest): Promise<Installation> {
  return apiRequest<Installation>('/inventory/install', { method: 'POST', body })
}

export function removePart(body: RemovePartRequest): Promise<Installation> {
  return apiRequest<Installation>('/inventory/remove', { method: 'POST', body })
}

export function fetchVehicleParts(
  vehicleId: string,
  includeHistory = false,
): Promise<VehiclePart[]> {
  return apiRequest<VehiclePart[]>(
    `/inventory/vehicles/${encodeURIComponent(vehicleId)}/parts`,
    { params: { include_history: includeHistory } },
  )
}

export function fetchPartVehicles(partId: string): Promise<PartVehicle[]> {
  return apiRequest<PartVehicle[]>(`/parts/${encodeURIComponent(partId)}/vehicles`)
}

/* --------------------------------- BOM ----------------------------------- */

export function fetchBoms(params: PaginationParams = {}): Promise<BomRevisionListResponse> {
  return apiRequest<BomRevisionListResponse>('/boms', {
    params: { limit: params.limit ?? 100, offset: params.offset },
  })
}

export function createBom(body: CreateBomRequest): Promise<BomRevision> {
  return apiRequest<BomRevision>('/boms', { method: 'POST', body })
}

export function fetchBom(id: string): Promise<BomDetail> {
  return apiRequest<BomDetail>(`/boms/${encodeURIComponent(id)}`)
}

export function addBomLine(id: string, body: CreateBomLineRequest): Promise<unknown> {
  return apiRequest(`/boms/${encodeURIComponent(id)}/lines`, { method: 'POST', body })
}

export function validateBom(id: string): Promise<BomValidation> {
  return apiRequest<BomValidation>(`/boms/${encodeURIComponent(id)}/validate`, { method: 'POST' })
}

export function releaseBom(id: string): Promise<BomRevision> {
  return apiRequest<BomRevision>(`/boms/${encodeURIComponent(id)}/release`, { method: 'POST' })
}

/* ----------------------------- configurations ---------------------------- */

export function fetchConfigurations(vehicleId: string): Promise<ConfigurationRevision[]> {
  return apiRequest<ConfigurationRevision[]>(
    `/vehicles/${encodeURIComponent(vehicleId)}/configurations`,
  )
}

export function createConfiguration(
  vehicleId: string,
  body: CreateConfigurationRequest,
): Promise<ConfigurationRevision> {
  return apiRequest<ConfigurationRevision>(
    `/vehicles/${encodeURIComponent(vehicleId)}/configurations`,
    { method: 'POST', body },
  )
}

export function updateConfiguration(
  id: string,
  body: UpdateConfigurationRequest,
): Promise<ConfigurationRevision> {
  return apiRequest<ConfigurationRevision>(`/configurations/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body,
  })
}

export function freezeConfiguration(id: string): Promise<ConfigurationSnapshot> {
  return apiRequest<ConfigurationSnapshot>(
    `/configurations/${encodeURIComponent(id)}/snapshot`,
    { method: 'POST' },
  )
}

export function fetchSnapshots(vehicleId: string): Promise<ConfigurationSnapshot[]> {
  return apiRequest<ConfigurationSnapshot[]>(
    `/vehicles/${encodeURIComponent(vehicleId)}/configuration-snapshots`,
  )
}

export function fetchSnapshot(id: string): Promise<ConfigurationSnapshot> {
  return apiRequest<ConfigurationSnapshot>(`/configuration-snapshots/${encodeURIComponent(id)}`)
}
