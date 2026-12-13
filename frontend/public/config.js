// Lokal udvikling: tom runtime-konfiguration → VITE_ENTRA_* bruges. I containeren erstattes
// filen af nginx-skabelonen nginx/templates/config.js.template (Fase 12, samme image pr. miljø).
globalThis.__RISK_CONFIG__ = {};
