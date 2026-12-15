import type { ApiErrorCode, ApiErrorEnvelope } from '@shared'

export type ApiErrorKind = 'http' | 'network' | 'timeout' | 'parse'

interface ApiErrorInit {
  kind: ApiErrorKind
  message: string
  status?: number | null
  code?: ApiErrorCode | null
  requestId?: string | null
}

/**
 * Normalised API failure.
 *
 * `kind` is a discriminant: callers can branch on transport failures
 * (`network`/`timeout`), HTTP failures (`http`, carrying status + gateway error
 * code) and malformed responses (`parse`). Every failure keeps the gateway
 * correlation id (`x-request-id` / `error.request_id`) so the UI can show it in
 * error states and toasts.
 */
export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly status: number | null
  readonly code: ApiErrorCode | null
  readonly requestId: string | null

  constructor(init: ApiErrorInit) {
    super(init.message)
    this.name = 'ApiError'
    this.kind = init.kind
    this.status = init.status ?? null
    this.code = init.code ?? null
    this.requestId = init.requestId ?? null
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError
}

export function isApiErrorEnvelope(value: unknown): value is ApiErrorEnvelope {
  if (typeof value !== 'object' || value === null || !('error' in value)) return false
  const { error } = value as { error?: unknown }
  if (typeof error !== 'object' || error === null) return false
  const candidate = error as Record<string, unknown>
  return typeof candidate.code === 'string' && typeof candidate.message === 'string'
}

export function isForbiddenError(error: unknown): boolean {
  return isApiError(error) && (error.status === 403 || error.code === 'FORBIDDEN')
}

export function isUnauthorizedError(error: unknown): boolean {
  return isApiError(error) && (error.status === 401 || error.code === 'UNAUTHORIZED')
}

export function isNotFoundError(error: unknown): boolean {
  return isApiError(error) && (error.status === 404 || error.code === 'NOT_FOUND')
}

/** True for 4xx responses that are a definitive answer rather than a transient fault. */
export function isClientError(error: unknown): boolean {
  return isApiError(error) && error.kind === 'http' && error.status !== null && error.status < 500
}

/** Human-safe message for any thrown value. Never includes secrets or tokens. */
export function apiErrorMessage(error: unknown, fallback = 'Something went wrong.'): string {
  if (isApiError(error)) {
    if (error.kind === 'http' && error.message) return error.message
    if (error.kind === 'timeout') return error.message
    if (error.kind === 'network') return error.message
    if (error.kind === 'parse') return error.message
  }
  if (error instanceof Error && error.message) return error.message
  return fallback
}

export interface ApiErrorDescription {
  title: string
  description: string
  requestId: string | null
}

const TITLE_BY_CODE: Partial<Record<ApiErrorCode, string>> = {
  UNAUTHORIZED: 'Session expired',
  FORBIDDEN: 'Permission denied',
  NOT_FOUND: 'Not found',
  VALIDATION_ERROR: 'Validation failed',
  RATE_LIMITED: 'Too many requests',
  UPSTREAM_UNAVAILABLE: 'Service unavailable',
  INTERNAL: 'Server error',
}

const TITLE_BY_STATUS: Record<number, string> = {
  400: 'Invalid request',
  401: 'Session expired',
  403: 'Permission denied',
  404: 'Not found',
  409: 'Conflict',
  422: 'Validation failed',
  429: 'Too many requests',
  500: 'Server error',
  502: 'Service unavailable',
  503: 'Service unavailable',
  504: 'Service unavailable',
}

/**
 * Project an API failure into copy suitable for an alert/toast, including the
 * gateway request id so operators can correlate with backend logs.
 */
export function describeApiError(
  error: unknown,
  options: { fallbackTitle?: string; context?: string } = {},
): ApiErrorDescription {
  const { fallbackTitle = 'Request failed', context } = options

  if (!isApiError(error)) {
    return {
      title: fallbackTitle,
      description: context ?? apiErrorMessage(error),
      requestId: null,
    }
  }

  const baseTitle =
    (error.code ? TITLE_BY_CODE[error.code] : undefined) ??
    (error.status !== null ? TITLE_BY_STATUS[error.status] : undefined) ??
    (error.kind === 'timeout' ? 'Request timed out' : undefined) ??
    (error.kind === 'network' ? 'API unreachable' : undefined) ??
    (error.kind === 'parse' ? 'Unexpected response' : undefined) ??
    fallbackTitle

  const message = context ? `${context} ${error.message}` : error.message
  const requestText = error.requestId ? ` Request ID: ${error.requestId}` : ''

  return {
    title: baseTitle,
    description: `${message}${requestText}`.trim(),
    requestId: error.requestId,
  }
}
