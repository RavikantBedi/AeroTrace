import { fileURLToPath, URL } from 'node:url'

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      // App source.
      '@': fileURLToPath(new URL('./src', import.meta.url)),
      // Shared, source-only contracts package (`packages/shared-typescript`).
      // Aliased to its index file: import only from the package root (`@shared`).
      '@shared': fileURLToPath(
        new URL('../../packages/shared-typescript/src/index.ts', import.meta.url),
      ),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      // The Phase 0 gateway serves the whole public API under /api/v1.
      // Same-origin in development so no CORS configuration is needed.
      '/api': {
        target: process.env.AEROTRACE_DEV_GATEWAY_URL ?? 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
  },
  // Default Vite behaviour made explicit: only VITE_* variables reach the client.
  envPrefix: 'VITE_',
})
