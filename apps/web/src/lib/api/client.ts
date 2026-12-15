import type { ApiErrorCode } from '@shared'

import { API_BASE_URL } from '../env'
import { getAccessToken, getRefreshToken } from '../auth/tokens'
import { ApiError, isApiErrorEnvelope } from './errors'

const API_PREFIX = '/api/v1'
const DEFAULT_TIMEOUT_MS = 30_000

/** Values accepted by the query-string builder; `undefined`, `null` and '' are omitted. */
export type QueryParamValue = string | number | boolean | null | undefined
export type QueryParams = Record<string, QueryParamValue>

export function buildQueryString(params?: QueryParams): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue
    if (typeof value === 'string' && value.trim() === '') continue
    search.set(key, String(value))
  }
  const serialised = search.toString()
  return serialised ? `?${serialised}` : ''
}

export function buildApiUrl(path: string, params?: QueryParams): string {
  const normalisedPath = path.startsWith('/') ? path : `/${path}`
  return `${API_BASE_URL}${API_PREFIX}${normalisedPath}${buildQueryString(params)}`
}

/* ------------------------------------------------------------------------- */
/* Silent refresh (single flight + implicit request queue)                     */
/* ------------------------------------------------------------------------- */

export type TokenRefresher = () => Promise<string | null>

let tokenRefresher: TokenRefresher | null = null
let refreshInFlight: Promise<string | null> | null = null

/**
 * Registered by the auth provider. The refresher rotates and persists the token
 * pair, then resolves the new access token (or null if the session is over).
 */
export function setTokenRefresher(refresher: TokenRefresher | null): void {
  tokenRefresher = refresher
}

/**
 * Single-flight refresh: every request that gets a 401 awaits this same promise,
 * so a burst of concurrent 401s produces exactly one `POST /auth/refresh`. The
 * awaiting requests are the queue; each retries once with the new token.
 */
export function refreshAccessTokenOnce(): Promise<string | null> {
  if (!tokenRefresher) return Promise.resolve(null)
  if (!refreshInFlight) {
    refreshInFlight = tokenRefresher().finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

/* ------------------------------------------------------------------------- */
/* Request execution                                                          */
/* ------------------------------------------------------------------------- */

export type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

export interface ApiRequestOptions {
  method?: HttpMethod
  /** JSON request body. Omit for GET/DELETE/204 requests. */
  body?: unknown
  responseType?: "blob"
  /** Query string parameters. */
  params?: QueryParams
  /** Attach the bearer token and allow silent refresh on 401. Default true. */
  auth?: boolean
  /** Per-request timeout. Default 30s (matches gateway timeout). */
  timeoutMs?: number
  /** Optional caller cancellation signal (TanStack Query abort). */
  signal?: AbortSignal
}

/**
 * Typed fetch wrapper for the AeroTrace gateway.
 *
 * - timeout via `AbortSignal.timeout`
 * - bearer token from the in-memory store
 * - one silent refresh + retry on 401
 * - normalised `ApiError` failures, including the `x-request-id` correlation id
 */
export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  return performRequest<T>(path, options, true)
}

async function performRequest<T>(
  path: string,
  options: ApiRequestOptions,
  allowRefresh: boolean,
): Promise<T> {
  const {
    method = 'GET',
    body,
    params,
    auth = true,
    timeoutMs = DEFAULT_TIMEOUT_MS,
    signal,
  } = options

  const headers = new Headers({ Accept: 'application/json' })
  if (body !== undefined) headers.set('Content-Type', body instanceof Blob ? 'application/octet-stream' : 'application/json')
  if (auth) {
    const token = getAccessToken()
    if (token) headers.set('Authorization', `Bearer ${token}`)
  }

  const timeoutSignal = AbortSignal.timeout(timeoutMs)
  const requestSignal = signal ? combineSignals(timeoutSignal, signal) : timeoutSignal

  let response: Response
  try {
    response = await fetch(buildApiUrl(path, params), {
      method,
      headers,
      body: body instanceof Blob ? body : body === undefined ? undefined : JSON.stringify(body),
      signal: requestSignal,
      // Bearer auth only: no cookies are sent, so no CSRF surface.
      credentials: 'omit',
      cache: 'no-store',
    })
  } catch (error) {
    if (signal?.aborted) throw error
    if (isAbortError(error)) {
      throw new ApiError({
        kind: 'timeout',
        message: `The AeroTrace API did not respond within ${Math.round(timeoutMs / 1000)}s.`,
      })
    }
    throw new ApiError({
      kind: 'network',
      message: 'Could not reach the AeroTrace API. Check that the gateway is running and reachable.',
    })
  }

  const headerRequestId = response.headers.get('x-request-id')

  if (response.status === 401 && auth && allowRefresh && getRefreshToken()) {
    const refreshedAccessToken = await refreshAccessTokenOnce()
    if (refreshedAccessToken) {
      // Retry exactly once with the refreshed token; a second 401 becomes a real error.
      return performRequest<T>(path, options, false)
    }
  }

  if (!response.ok) {
    throw await toHttpApiError(response, headerRequestId)
  }

  if (options.responseType === 'blob') return (await response.blob()) as T
  if (response.status === 204) {
    return undefined as T
  }

  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError({
      kind: 'parse',
      status: response.status,
      requestId: headerRequestId,
      message: 'The AeroTrace API returned a response that could not be parsed as JSON.',
    })
  }
}

/* ------------------------------------------------------------------------- */
/* Helpers                                                                    */
/* ------------------------------------------------------------------------- */

function combineSignals(timeoutSignal: AbortSignal, callerSignal: AbortSignal): AbortSignal {
  const controller = new AbortController()
  const abort = () => controller.abort()
  if (timeoutSignal.aborted || callerSignal.aborted) {
    controller.abort()
    return controller.signal
  }
  timeoutSignal.addEventListener('abort', abort, { once: true })
  callerSignal.addEventListener('abort', abort, { once: true })
  return controller.signal
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    (error as { name?: unknown }).name === 'AbortError'
  )
}

function isErrorCode(value: unknown): value is ApiErrorCode {
  return (
    value === 'UNAUTHORIZED' ||
    value === 'FORBIDDEN' ||
    value === 'NOT_FOUND' ||
    value === 'VALIDATION_ERROR' ||
    value === 'RATE_LIMITED' ||
    value === 'UPSTREAM_UNAVAILABLE' ||
    value === 'INTERNAL'
  )
}

function defaultMessageForStatus(status: number): string {
  switch (status) {
    case 400:
      return 'The request was rejected as invalid.'
    case 401:
      return 'Your session is no longer valid. Please sign in again.'
    case 403:
      return 'You do not have permission to perform this action.'
    case 404:
      return 'The requested resource was not found.'
    case 409:
      return 'The request conflicts with the current state of the resource.'
    case 422:
      return 'The request failed validation.'
    case 429:
      return 'Too many requests. Please retry in a moment.'
    case 502:
    case 503:
    case 504:
      return 'A required AeroTrace service is currently unavailable.'
    default:
      return status >= 500
        ? 'The AeroTrace API encountered an internal error.'
        : 'The request failed.'
  }
}

async function toHttpApiError(response: Response, headerRequestId: string | null): Promise<ApiError> {
  let code: ApiErrorCode | null = null
  let message = defaultMessageForStatus(response.status)
  let requestId = headerRequestId

  try {
    const payload: unknown = await response.json()
    if (isApiErrorEnvelope(payload)) {
      if (isErrorCode(payload.error.code)) code = payload.error.code
      if (typeof payload.error.message === 'string' && payload.error.message.trim().length > 0) {
        message = payload.error.message
      }
      if (typeof payload.error.request_id === 'string' && payload.error.request_id.length > 0) {
        requestId = payload.error.request_id
      }
    }
  } catch {
    // Error bodies are not guaranteed to be JSON (e.g. proxy failures); keep defaults.
  }

  return new ApiError({
    kind: 'http',
    status: response.status,
    code,
    message,
    requestId,
  })
}
