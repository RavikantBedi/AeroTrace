/**
 * Build-time environment configuration.
 *
 * Only variables prefixed with `VITE_` are exposed to client code. Nothing here
 * is secret: the browser bundle must never contain credentials.
 */

const rawApiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').trim()

/**
 * Empty means "same origin". In development the Vite proxy forwards `/api` to the
 * gateway at http://localhost:8000, so same-origin is the correct default.
 */
export const API_BASE_URL = rawApiBaseUrl.replace(/\/+$/, '')

export const APP_NAME = (import.meta.env.VITE_APP_NAME ?? '').trim() || 'AeroTrace'

/** True when a non-empty VITE_API_BASE_URL was supplied at build time. */
export const HAS_EXPLICIT_API_BASE = API_BASE_URL.length > 0
