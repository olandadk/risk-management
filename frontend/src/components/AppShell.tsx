import { useTranslation } from 'react-i18next';
import { Outlet } from 'react-router';
import { LanguageSwitcher } from './LanguageSwitcher';

/**
 * Global app-shell (05 §4.1). Tenant-/enhedskontekst, brugermenu og venstre navigation
 * tilføjes, når identitet og enheder findes (Fase 3/4).
 */
export function AppShell() {
  const { t } = useTranslation();
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        {t('shell.skipToContent')}
      </a>
      <header className="topbar">
        <span className="product-name">{t('app.productName')}</span>
        <LanguageSwitcher />
      </header>
      <main id="main-content" className="content" tabIndex={-1}>
        <Outlet />
      </main>
      <div id="feedback-region" className="visually-hidden" role="status" aria-live="polite" />
    </div>
  );
}
