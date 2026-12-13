/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Entra app-registreringens klient-ID (SPA). Uden værdi er login ikke konfigureret. */
  readonly VITE_ENTRA_CLIENT_ID?: string;
  /** Authority, fx https://login.microsoftonline.com/organizations eller en kundetenant. */
  readonly VITE_ENTRA_AUTHORITY?: string;
  /** Delegeret API-scope (04 securitySchemes.entraBearer). */
  readonly VITE_ENTRA_API_SCOPE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

interface Window {
  /** Runtime-konfiguration fra `/config.js` (nginx, Fase 12). */
  __RISK_CONFIG__?: import('./auth/msalAuthService').RuntimeConfig;
}
