import { useTranslation } from 'react-i18next';
import { Outlet } from 'react-router';
import { FeedbackProvider } from './FeedbackRegion';
import { LanguageSwitcher } from './LanguageSwitcher';
import { SideNav } from './SideNav';
import { TenantContextBadge } from './TenantContextBadge';
import { UnitSwitcher } from './UnitSwitcher';
import { UserMenu } from './UserMenu';

/**
 * Global app-shell (05 §4.1): produktnavn, aktiv tenant og enhed, sprogskifter, brugermenu,
 * venstre navigation og global feedbackregion.
 */
export function AppShell() {
  const { t } = useTranslation();
  return (
    <FeedbackProvider>
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        {t('shell.skipToContent')}
      </a>
      <header className="topbar">
        <span className="product-name">{t('app.productName')}</span>
        <TenantContextBadge />
        <UnitSwitcher />
        <span className="topbar__spacer" />
        <LanguageSwitcher />
        <UserMenu />
      </header>
      <div className="shell-body">
        <SideNav />
        <main id="main-content" className="content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
    </FeedbackProvider>
  );
}
