import { useTranslation } from 'react-i18next';
import { NavLink } from 'react-router';
import { useSession } from '../contexts/session';
import { useAdminCapabilities } from '../features/members/permissions';
import { useActiveUnit } from '../features/units/useActiveUnit';

/**
 * Venstre navigation (05 §4.2–4.3). Menupunkter følger rolle (UX-A04). Tenantadministration
 * følger rækkefølgen i 05 §4.3, inkl. »Opsætningsguide« (UX-022, F5-11), som altid kan genåbnes
 * (ONB-004, UX-A40).
 */
/** Enhedsadministration (05 §4.2 pkt. 6). */
const UNIT_SETTINGS = [
  ['members', 'nav.unitMembers'],
  ['objectives', 'nav.unitObjectives'],
  ['categories', 'nav.unitCategories'],
  ['matrix', 'nav.unitMatrix'],
] as const;

interface SideNavProps {
  id?: string;
  /** Drawer-tilstand på smalle skærme (05 §11.4); på brede skærme vises navigationen altid. */
  open?: boolean;
  onClose?(): void;
}

export function SideNav(props: SideNavProps) {
  const { activeTenant } = useSession();
  if (!activeTenant) return null;
  return <TenantNav {...props} />;
}

function TenantNav({ id, open = false, onClose }: SideNavProps) {
  const { t } = useTranslation();
  const { unit } = useActiveUnit();
  const { isTenantAdmin, mayAdministerUnitMembers } = useAdminCapabilities();

  return (
    <nav
      id={id}
      className={`sidenav${open ? ' is-open' : ''}`}
      aria-label={t('nav.label')}
      onKeyDown={(event) => {
        if (open && event.key === 'Escape') onClose?.();
      }}
    >
      {unit ? (
        <div className="sidenav__section">
          <h2 className="sidenav__heading">{unit.name}</h2>
          <ul className="sidenav__list">
            <li>
              <NavLink className="sidenav__link" to={`/u/${unit.id}/dashboard`}>
                {t('nav.dashboard')}
              </NavLink>
            </li>
            <li>
              <NavLink className="sidenav__link" to={`/u/${unit.id}/risks`}>
                {t('nav.risks')}
              </NavLink>
            </li>
            <li>
              <NavLink className="sidenav__link" to={`/u/${unit.id}/imports/new`}>
                {t('nav.import')}
              </NavLink>
            </li>
            <li>
              <NavLink className="sidenav__link" to={`/u/${unit.id}/reports`}>
                {t('nav.reports')}
              </NavLink>
            </li>
            <li>
              <NavLink className="sidenav__link" to={`/u/${unit.id}/trash`}>
                {t('nav.trash')}
              </NavLink>
            </li>
            {mayAdministerUnitMembers
              ? UNIT_SETTINGS.map(([section, label]) => (
                  <li key={section}>
                    <NavLink className="sidenav__link" to={`/u/${unit.id}/settings/${section}`}>
                      {t(label)}
                    </NavLink>
                  </li>
                ))
              : null}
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
              <li>
                <NavLink className="sidenav__link" to="/admin/catalogs/objectives">
                  {t('nav.adminObjectives')}
                </NavLink>
              </li>
              <li>
                <NavLink className="sidenav__link" to="/admin/catalogs/categories">
                  {t('nav.adminCategories')}
                </NavLink>
              </li>
              <li>
                <NavLink className="sidenav__link" to="/admin/matrix">
                  {t('nav.adminMatrix')}
                </NavLink>
              </li>
              <li>
                <NavLink className="sidenav__link" to="/admin/branding">
                  {t('nav.adminBranding')}
                </NavLink>
              </li>
              <li>
                <NavLink className="sidenav__link" to="/onboarding">
                  {t('nav.onboarding')}
                </NavLink>
              </li>
              <li>
                <NavLink className="sidenav__link" to="/admin/audit">
                  {t('nav.adminAudit')}
                </NavLink>
              </li>
            </>
          ) : null}
        </ul>
      </div>
    </nav>
  );
}
