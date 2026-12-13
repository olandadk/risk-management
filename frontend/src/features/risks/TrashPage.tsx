import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useOutletContext, useSearchParams } from 'react-router';
import { EmptyState } from '../../components/EmptyState';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import type { UnitOutletContext } from '../units/UnitLayout';
import { useDeletedRisks, type RiskDetail, type RiskSummary } from './api';
import { RestoreDialog } from './RiskDialogs';
import { useFormatDate } from './helpers';
import { StatusBadge } from './RiskBadges';

/**
 * `/u/:unitId/trash` (UX-016, DEL-001–DEL-004): Risk ID, titel, tidligere status, slettet af,
 * slettet tidspunkt og ansvarlig enhed. »Slettet af/tidspunkt« kommer fra `RiskSummary.deletedBy`
 * og `deletedAt` (CR-2026-12-12-fase6-risks F6-11). Ingen permanent sletning i MVP.
 */
export function TrashPage() {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const [params, setParams] = useSearchParams();
  const cursor = params.get('cursor') ?? undefined;
  const deleted = useDeletedRisks(activeTenant?.id ?? '', { unitType: unit.unitType, unitId: unit.id }, cursor);
  const [restoring, setRestoring] = useState<RiskSummary | null>(null);
  const [restored, setRestored] = useState<RiskDetail | null>(null);
  const items = deleted.data?.items ?? [];

  return (
    <>
      <PageHeader title={t('risk.trash.title')} help={t('risk.trash.help')} breadcrumb={[activeTenant?.name, unit.name]} />
      {restored ? (
        <div className="notice" role="status">
          <p>
            {t('risk.trash.restoredLink', { code: restored.riskCode })}{' '}
            <Link to={`/u/${unit.id}/risks/${restored.id}`}>{t('risk.trash.openRisk', { code: restored.riskCode })}</Link>
          </p>
        </div>
      ) : null}
      {deleted.isPending || (deleted.error && !deleted.data) ? (
        <QueryState query={deleted} />
      ) : items.length === 0 ? (
        <EmptyState title={t('risk.trash.empty')} body={t('risk.trash.emptyBody')} />
      ) : (
        <section className="panel" aria-labelledby="trash-title">
          <div className="panel__header">
            <h2 id="trash-title" className="panel__title">
              {t('risk.trash.listTitle')}
            </h2>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t('risk.column.riskCode')}</th>
                  <th scope="col">{t('risk.column.title')}</th>
                  <th scope="col">{t('risk.trash.previousStatus')}</th>
                  <th scope="col">{t('risk.trash.deletedBy')}</th>
                  <th scope="col">{t('risk.trash.deletedAt')}</th>
                  <th scope="col">{t('risk.field.ownerUnit')}</th>
                  <th scope="col">
                    <span className="visually-hidden">{t('common.actions')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((risk) => (
                  <tr key={risk.id}>
                    <td>{risk.riskCode}</td>
                    <td>
                      <span className="table__primary">{risk.title}</span>
                    </td>
                    <td>
                      <StatusBadge status={risk.status} />
                    </td>
                    <td>{risk.deletedBy?.displayName ?? '–'}</td>
                    <td>{formatDate(risk.deletedAt, true)}</td>
                    <td>{risk.ownerUnit.name}</td>
                    <td>
                      <div className="table__actions">
                        <button type="button" className="button button--small" onClick={() => setRestoring(risk)}>
                          {t('risk.action.restore')}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {deleted.data?.meta.hasMore && deleted.data.meta.nextCursor ? (
            <div className="form-actions">
              <button type="button" className="button" onClick={() => setParams({ cursor: deleted.data?.meta.nextCursor ?? '' })}>
                {t('risk.register.nextPage')}
              </button>
            </div>
          ) : null}
        </section>
      )}
      {restoring ? <RestoreDialog risk={restoring} onClose={() => setRestoring(null)} onDone={setRestored} /> : null}
    </>
  );
}
