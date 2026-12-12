import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { useSession } from '../contexts/session';

/** Brugermenu med profil, tenantskift og log ud (05 §4.1). Native <details> er tastaturbetjent. */
export function UserMenu() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { me, clearTenant, logout } = useSession();
  if (!me) return null;

  return (
    <details className="user-menu">
      <summary>
        <span className="visually-hidden">{t('shell.user.menu')}: </span>
        {me.user.displayName}
      </summary>
      <div className="user-menu__panel">
        {me.tenants.length > 1 ? (
          <button
            type="button"
            className="button"
            onClick={() => {
              clearTenant();
              navigate('/select-tenant');
            }}
          >
            {t('shell.user.switchTenant')}
          </button>
        ) : null}
        <button type="button" className="button" onClick={() => void logout()}>
          {t('shell.user.logout')}
        </button>
      </div>
    </details>
  );
}
