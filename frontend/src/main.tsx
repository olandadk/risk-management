import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createApiClient } from './api/client';
import { App } from './app/App';
import { entraConfigFromEnv, MsalAuthService } from './auth/msalAuthService';
import { detectInitialLanguage, initI18n } from './i18n';
import './styles/global.css';
import './styles/zones.css';

const container = document.getElementById('root');
if (!container) throw new Error('Root element mangler');

const auth = new MsalAuthService(
  entraConfigFromEnv(import.meta.env, window.__RISK_CONFIG__),
  window.location.origin,
);
const api = createApiClient({ getAccessToken: () => auth.getAccessToken() });

// Sprog før profilsproget kendes (F1-03); MeContext.preferredLanguage overtager efter login.
void Promise.all([initI18n(detectInitialLanguage(navigator.languages)), auth.initialize()]).then(() => {
  createRoot(container).render(
    <StrictMode>
      <App services={{ api, auth }} />
    </StrictMode>,
  );
});
