import { useTranslation } from 'react-i18next';
import { useSession } from '../contexts/session';
import { useTenantConfig } from '../features/tenants/useTenantConfig';

/** Aktiv tenant som synlig kontekst (UX-A01, 05 §15: navn – aldrig kun ID). */
export function TenantContextBadge() {
  const { activeTenant } = useSession();
  // Ingen tenant-query uden aktiv tenant (tenantcachen skal være tom efter skift, UX-A02).
  if (!activeTenant) return null;
  return <ActiveTenantBadge tenantId={activeTenant.id} fallbackName={activeTenant.name} />;
}

function ActiveTenantBadge({ tenantId, fallbackName }: { tenantId: string; fallbackName: string }) {
  const { t } = useTranslation();
  const config = useTenantConfig(tenantId);
  const logoUrl = config.data?.branding.logoUrl;
  return (
    <span className="tenant-context">
      {logoUrl ? <img className="tenant-context__logo" src={logoUrl} alt="" referrerPolicy="no-referrer" /> : null}
      <span className="visually-hidden">{t('shell.activeTenant')}: </span>
      <span className="tenant-context__name">{config.data?.name ?? fallbackName}</span>
    </span>
  );
}
