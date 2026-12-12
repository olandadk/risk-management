import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { PageHeader } from '../../components/PageHeader';
import { useSession } from '../../contexts/session';

/**
 * UX-002: vælg én isoleret virksomhedsprofil. Kortliste med tenantnavn og brugerens tenantrolle.
 * Valget er kun en selector; backend validerer medlemskab (ORG-006).
 */
export function SelectTenantPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { me, activeTenant, selectTenant } = useSession();
  const tenants = me?.tenants ?? [];

  return (
    <>
      <PageHeader title={t('tenant.select.title')} help={t('tenant.select.help')} />
      <ul className="card-list" aria-label={t('tenant.select.listLabel')}>
        {tenants.map((tenant) => (
          <li key={tenant.id}>
            <button
              type="button"
              className="card card--action"
              aria-current={tenant.id === activeTenant?.id ? 'true' : undefined}
              onClick={() => {
                selectTenant(tenant.id);
                navigate('/');
              }}
            >
              <span className="card__title">{tenant.name}</span>
              <span className="card__meta">{t(`tenant.role.${tenant.tenantRole}`)}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
