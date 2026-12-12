import { useTranslation } from 'react-i18next';
import { useOutletContext } from 'react-router';
import { Badge } from '../../components/Badge';
import { EmptyState } from '../../components/EmptyState';
import { PageHeader } from '../../components/PageHeader';
import { useSession } from '../../contexts/session';
import { programOf } from './api';
import type { UnitOutletContext } from './UnitLayout';

/**
 * Enhedens startside (`/u/:unitId/dashboard`). Dashboardet (UX-004) bygges i Fase 8; indtil da
 * vises enhedskonteksten og en tom tilstand uden fiktive data.
 */
export function UnitHomePage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const program = programOf(unit);
  return (
    <>
      <PageHeader title={unit.name} breadcrumb={[activeTenant?.name, unit.name]} />
      <div className="card__badges unit-meta">
        <Badge tone="strong">{t(`unit.type.${unit.unitType}`)}</Badge>
        <Badge>
          {t('unit.field.code')}: {unit.code}
        </Badge>
        {program ? (
          <Badge>
            {t('unit.field.program')}: {program.name}
          </Badge>
        ) : null}
        {unit.isActive ? null : <Badge tone="muted">{t('common.inactive')}</Badge>}
      </div>
      <EmptyState title={t('unit.home.title')} body={t('unit.home.body')} />
    </>
  );
}
