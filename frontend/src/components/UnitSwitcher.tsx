import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useSession } from '../contexts/session';
import { useActiveUnit } from '../features/units/useActiveUnit';

/** Aktiv enhed som synlig kontekst i toplinjen med skift til enhedsvalg (05 §4.1, UX-A01). */
export function UnitSwitcher() {
  const { activeTenant } = useSession();
  if (!activeTenant) return null;
  return <ActiveUnit />;
}

function ActiveUnit() {
  const { t } = useTranslation();
  const { unit } = useActiveUnit();
  return (
    <span className="unit-switcher">
      {unit ? (
        <>
          <span className="unit-switcher__label">{t(`unit.type.${unit.unitType}`)}:</span>
          <span className="tenant-context__name">{unit.name}</span>
          <Link to="/select-unit" className="button button--ghost button--small">
            {t('shell.unit.switch')}
          </Link>
        </>
      ) : (
        <Link to="/select-unit" className="button button--small">
          {t('shell.unit.choose')}
        </Link>
      )}
    </span>
  );
}
