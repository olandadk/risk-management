import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Outlet, useLocation } from 'react-router';
import { useSession } from '../contexts/session';
import { OnboardingOffer } from '../features/onboarding/OnboardingOffer';
import { FeedbackProvider } from './FeedbackRegion';
import { LanguageSwitcher } from './LanguageSwitcher';
import { SideNav } from './SideNav';
import { TenantContextBadge } from './TenantContextBadge';
import { UnitSwitcher } from './UnitSwitcher';
import { UserMenu } from './UserMenu';

/**
 * Global app-shell (05 §4.1): produktnavn, aktiv tenant og enhed, sprogskifter, brugermenu,
 * venstre navigation og global feedbackregion.
 *
 * På smalle skærme kollapser navigationen til en drawer (05 §11.4) med en knap, der angiver
 * `aria-expanded`. Draweren lukkes ved navigation (ny route) og med Escape, hvorefter fokus
 * returnerer til knappen (05 §12 pkt. 2).
 */
export function AppShell() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const location = useLocation();
  // Draweren er åben for den route, den blev åbnet på; navigation lukker den uden en effect.
  const [openFor, setOpenFor] = useState<string | null>(null);
  const navOpen = openFor === location.pathname;
  const toggleRef = useRef<HTMLButtonElement>(null);
  return (
    <FeedbackProvider>
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        {t('shell.skipToContent')}
      </a>
      <header className="topbar">
        {activeTenant ? (
          <button
            ref={toggleRef}
            type="button"
            className="button button--small nav-toggle"
            aria-expanded={navOpen}
            aria-controls="app-sidenav"
            onClick={() => setOpenFor(navOpen ? null : location.pathname)}
          >
            {t(navOpen ? 'shell.nav.close' : 'shell.nav.open')}
          </button>
        ) : null}
        <span className="product-name">{t('app.productName')}</span>
        <TenantContextBadge />
        <UnitSwitcher />
        <span className="topbar__spacer" />
        <LanguageSwitcher />
        <UserMenu />
      </header>
      <div className="shell-body">
        <SideNav
          id="app-sidenav"
          open={navOpen}
          onClose={() => {
            setOpenFor(null);
            toggleRef.current?.focus();
          }}
        />
        <main id="main-content" className="content" tabIndex={-1}>
          <OnboardingOffer />
          <Outlet />
        </main>
      </div>
    </div>
    </FeedbackProvider>
  );
}
