import { QueryClient } from '@tanstack/react-query'

import { isApiError } from '../api/errors'

/**
 * Shared query client.
 *
 * Retry policy: never retry client errors (4xx are definitive: bad credentials,
 * missing role, validation failure), retry transient failures at most twice.
 * Live operational data is refetched on an interval where it matters (system
 * health) rather than aggressively on every render.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      refetchOnWindowFocus: false,
      retry: (failureCount, error) => {
        if (isApiError(error) && error.kind === 'http' && error.status !== null) {
          if (error.status >= 400 && error.status < 500) return false
        }
        return failureCount < 2
      },
    },
    mutations: {
      retry: false,
    },
  },
})
