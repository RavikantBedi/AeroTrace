import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import type { MeResponse } from '@shared'

import { refreshAccessTokenOnce, setTokenRefresher } from '@/lib/api/client'
import {
  fetchCurrentUser,
  loginRequest,
  logoutRequest,
  refreshTokenRequest,
} from '@/lib/api/endpoints'
import { tokenStore } from '@/lib/auth/tokens'
import { queryClient } from '@/lib/query/queryClient'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

interface AuthValue {
  status: AuthStatus
  user: MeResponse | null
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  can: (permission: string) => boolean
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }): JSX.Element {
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [user, setUser] = useState<MeResponse | null>(null)

  const establish = useCallback(async (): Promise<boolean> => {
    try {
      const me = await fetchCurrentUser()
      setUser(me)
      setStatus('authenticated')
      return true
    } catch {
      setUser(null)
      setStatus('anonymous')
      return false
    }
  }, [])

  useEffect(() => {
    // Silent refresh: rotate the stored refresh token and retry once on 401.
    setTokenRefresher(async () => {
      const refresh = tokenStore.getRefreshToken()
      if (!refresh) return null
      try {
        const tokens = await refreshTokenRequest({ refresh_token: refresh })
        tokenStore.setTokens(tokens)
        return tokens.access_token
      } catch {
        tokenStore.clear()
        queryClient.clear()
        setUser(null)
        setStatus('anonymous')
        return null
      }
    })

    let active = true
    void refreshAccessTokenOnce().then((token) => {
      if (!active) return
      if (token) void establish()
      else setStatus('anonymous')
    })
    return () => {
      active = false
      setTokenRefresher(null)
    }
  }, [establish])

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await loginRequest({ email, password })
      tokenStore.setTokens(tokens)
      const ok = await establish()
      if (!ok) throw new Error('Signed in, but the session could not be loaded.')
    },
    [establish],
  )

  const logout = useCallback(async () => {
    const refresh = tokenStore.getRefreshToken()
    try {
      if (refresh) await logoutRequest({ refresh_token: refresh })
    } catch {
      // Logging out locally must always succeed.
    }
    tokenStore.clear()
    queryClient.clear()
    setUser(null)
    setStatus('anonymous')
  }, [])

  const can = useCallback(
    (permission: string) => {
      if (!user) return false
      return user.permissions.includes('*') || user.permissions.includes(permission)
    },
    [user],
  )

  const value = useMemo<AuthValue>(
    () => ({ status, user, login, logout, can }),
    [status, user, login, logout, can],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within an AuthProvider')
  return context
}
