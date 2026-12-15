/**
 * AeroTrace shared TypeScript contracts.
 *
 * Consumers should import from `@aerotrace/shared-typescript` (the web app maps
 * this to `@shared` through a Vite/TypeScript path alias). The package is
 * source-only: it is typechecked directly by consuming projects, so no build
 * step is required.
 */

export * from './api'
export * from './events'
