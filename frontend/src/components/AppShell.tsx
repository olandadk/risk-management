import { useTranslation } from 'react-i18next';
import { Outlet } from 'react-router';
import { LanguageSwitcher } from './LanguageSwitcher';
import { TenantContextBadge } from './TenantContextBadge';
import { UserMenu } from './UserMenu';

/**
 * Global app-shell (05 §4.1): produktnavn, aktiv tenant, sprogskifter og brugermenu.
 * Aktiv enhed og venstre navigation kommer med enhederne (Fase 4).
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
        <TenantContextBadge />
        <span className="topbar__spacer" />
        <LanguageSwitcher />
        <UserMenu />
      </header>
      <main id="main-content" className="content" tabIndex={-1}>
        <Outlet />
      </main>
      <div id="feedback-region" className="visually-hidden" role="status" aria-live="polite" />
    </div>
  );
}
