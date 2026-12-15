import type { TokenResponse } from '@shared'

/**
 * In-memory access token + persisted refresh token.
 *
 * TRADEOFF (deliberate, documented): the short-lived access token is kept only
 * in a module variable so it is never readable from storage by injected scripts,
 * while the long-lived refresh token is persisted in `localStorage` so a page
 * reload does not force a re-login. Any XSS on this origin can therefore read
 * the refresh token — the mitigation is a strict CSP, no
 * `dangerouslySetInnerHTML`, server-side refresh-token rotation (the API rotates
 * on every refresh), and short access-token TTLs. The production-grade
 * alternative is an httpOnly, Secure, SameSite refresh cookie issued by a BFF;
 * that requires gateway changes and is intentionally out of Phase 0 scope.
 */

const REFRESH_TOKEN_STORAGE_KEY = 'aerotrace.auth.refresh-token'

let accessToken: string | null = null

function safeRead(): string | null {
  try {
    return window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)
  } catch {
    // Storage can be unavailable (private mode / blocked cookies). Authentication
    // then works for the current tab only, until the next reload.
    return null
  }
}

function safeWrite(value: string): void {
  try {
    window.localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, value)
  } catch {
    // Non-fatal: keep the token in memory for this tab.
  }
}

function safeRemove(): void {
  try {
    window.localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY)
  } catch {
    // Non-fatal.
  }
}

/** Convenience accessors for the API client (which imports them by name). */
export function getAccessToken(): string | null {
  return tokenStore.getAccessToken()
}

export function getRefreshToken(): string | null {
  return tokenStore.getRefreshToken()
}

export const tokenStore = {
  getAccessToken(): string | null {
    return accessToken
  },

  getRefreshToken(): string | null {
    return safeRead()
  },

  hasRefreshToken(): boolean {
    const token = safeRead()
    return token !== null && token.length > 0
  },

  /** Store a freshly issued token pair. Always overwrite the rotated refresh token. */
  setTokens(tokens: Pick<TokenResponse, 'access_token' | 'refresh_token'>): void {
    accessToken = tokens.access_token
    if (tokens.refresh_token) safeWrite(tokens.refresh_token)
  },

  /** Replace only the access token (used by silent refresh if no rotation occurs). */
  setAccessToken(token: string): void {
    accessToken = token
  },

  clear(): void {
    accessToken = null
    safeRemove()
  },
}
