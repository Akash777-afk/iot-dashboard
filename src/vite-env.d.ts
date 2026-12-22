/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "true" in demo mode (see .env.demo): no backend, no sign-in, snapshot data. */
  readonly VITE_DEMO_MODE?: string;
  /** Backend address for a production build hosted separately from the API. */
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
