/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Public API base URL; empty string means same-origin (Vite proxy in dev). */
  readonly VITE_API_BASE_URL?: string
  /** Product display name. */
  readonly VITE_APP_NAME?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
