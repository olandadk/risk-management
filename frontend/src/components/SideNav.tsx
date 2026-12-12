import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router';
import { useSession } from '../contexts/session';
import { useAdminCapabilities } from '../features/members/permissions';
import { useActiveUnit } from '../features/units/useActiveUnit';

/**
 * Venstre navigation (05 §4.2–4.3). Menupunkter følger rolle (UX-A04); kun implementerede
 * skærme vises. Øvrige punkter (risici, import, rapporter …) tilføjes i deres faser.
 */
export function SideNav() {
  const { activeTenant } = useSession();
  if (!activeTenant) return null;
  return <TenantNav />;
}

function TenantNav() {
  const { t } = useTranslation();
  const { unit } = useActiveUnit();
  const { isTenantAdmin, mayAdministerUnitMembers } = useAdminCapabilities();

  return (
    <nav className="sidenav" aria-label={t('nav.label')}>
      {unit ? (
        <div className="sidenav__section">
          <h2 className="sidenav__heading">{unit.name}</h2>
          <ul className="sidenav__list">
            <li>
              <NavLink className="sidenav__link" to={`/u/${unit.id}/dashboard`}>
                {t('nav.dashboard')}
              </NavLink>
            </li>
            {mayAdministerUnitMembers ? (
              <li>
                <NavLink className="sidenav__link" to={`/u/${unit.id}/settings/members`}>
                  {t('nav.unitMembers')}
                </NavLink>
              </li>
            ) : null}
          </ul>
        </div>
      ) : null}
      <div className="sidenav__section">
        <h2 className="sidenav__heading">{t('nav.tenant')}</h2>
        <ul className="sidenav__list">
          <li>
            <NavLink className="sidenav__link" to="/select-unit">
              {t('nav.selectUnit')}
            </NavLink>
          </li>
          {isTenantAdmin ? (
            <>
              <li>
                <NavLink className="sidenav__link" to="/admin/units">
                  {t('nav.adminUnits')}
                </NavLink>
              </li>
              <li>
                <NavLink className="sidenav__link" to="/admin/users">
                  {t('nav.adminUsers')}
                </NavLink>
              </li>
            </>
          ) : null}
        </ul>
      </div>
    </nav>
  );
}
