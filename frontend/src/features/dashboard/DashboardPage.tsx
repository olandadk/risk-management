import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useOutletContext, useSearchParams } from 'react-router';
import { Badge } from '../../components/Badge';
import { EmptyState } from '../../components/EmptyState';
import { Modal } from '../../components/Modal';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { useUnitMatrix } from '../matrix/api';
import { MatrixGrid } from '../matrix/MatrixGrid';
import type { RiskStatus } from '../risks/api';
import { StatusBadge, ZoneBadge } from '../risks/RiskBadges';
import { useFormatDate } from '../risks/helpers';
import type { UnitOutletContext } from '../units/UnitLayout';
import {
  activeRiskCount,
  colorCount,
  DEFAULT_RISK_TYPE,
  markersByCell,
  RISK_TYPES,
  useActionsDue,
  useDashboardMatrix,
  useDashboardSummary,
  useReviewsDue,
  type DashboardSummary,
  type MatrixRiskMarker,
  type RiskType,
} from './api';

/** Ved flere risici i én celle vises antal og en liste (DSH-009). */
const MAX_IDS_IN_CELL = 3;

function isRiskType(value: string | null): value is RiskType {
  return value !== null && (RISK_TYPES as readonly string[]).includes(value);
}

/**
 * `/u/:unitId/dashboard` (UX-004, DSH-001–DSH-011). Kun enhedens egne, aktiverede og ikke-slettede
 * risici; alle tal kommer fra API'et (F8-02). Vurderingstypen ligger i URL'en (deep-link).
 */
export function DashboardPage() {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const { unit } = useOutletContext<UnitOutletContext>();
  const [params, setParams] = useSearchParams();
  const param = params.get('riskType');
  const riskType: RiskType = isRiskType(param) ? param : DEFAULT_RISK_TYPE;
  const scope = { unitType: unit.unitType, unitId: unit.id };
  const summary = useDashboardSummary(tenantId, scope, riskType);

  function selectType(next: RiskType) {
    setParams(next === DEFAULT_RISK_TYPE ? {} : { riskType: next });
  }

  return (
    <>
      <PageHeader title={unit.name} breadcrumb={[activeTenant?.name, unit.name, t('nav.dashboard')]} />
      <div className="card__badges unit-meta">
        <Badge tone="strong">{t(`unit.type.${unit.unitType}`)}</Badge>
        <Badge>
          {t('unit.field.code')}: {unit.code}
        </Badge>
        {summary.dataUpdatedAt ? (
          <span className="table__secondary">
            {t('dashboard.updatedAt', { date: formatDate(new Date(summary.dataUpdatedAt).toISOString(), true) })}
          </span>
        ) : null}
      </div>
      <p className="panel__help">{t('dashboard.scope')}</p>
      {summary.data ? <KpiRow summary={summary.data} riskType={riskType} /> : <QueryState query={summary} lines={2} />}
      <div className="dashboard-grid">
        <MatrixPanel riskType={riskType} onSelectType={selectType} />
        {summary.data ? <Distributions summary={summary.data} riskType={riskType} /> : null}
      </div>
      <div className="dashboard-grid">
        <ActionsDuePanel />
        <ReviewsDuePanel />
      </div>
    </>
  );
}

function KpiRow({ summary, riskType }: { summary: DashboardSummary; riskType: RiskType }) {
  const { t } = useTranslation();
  const kpis: { key: string; label: string; value: number; alert?: boolean }[] = [
    { key: 'active', label: t('dashboard.kpi.active'), value: activeRiskCount(summary) },
    {
      key: 'red',
      label: t('dashboard.kpi.red', { type: t(`dashboard.riskType.${riskType}`) }),
      value: colorCount(summary, 'RED'),
      alert: colorCount(summary, 'RED') > 0,
    },
    {
      key: 'reviews',
      label: t('dashboard.kpi.overdueReviews'),
      value: summary.overdueReviews,
      alert: summary.overdueReviews > 0,
    },
    {
      key: 'actions',
      label: t('dashboard.kpi.overdueActions'),
      value: summary.overdueActions,
      alert: summary.overdueActions > 0,
    },
  ];
  return (
    <ul className="kpi-row" aria-label={t('dashboard.kpi.label')}>
      {kpis.map((kpi) => (
        <li key={kpi.key} className={kpi.alert ? 'card kpi kpi--alert' : 'card kpi'}>
          <span className="kpi__value">{kpi.value}</span>
          <span className="kpi__label">{kpi.label}</span>
        </li>
      ))}
    </ul>
  );
}

function MatrixPanel({ riskType, onSelectType }: { riskType: RiskType; onSelectType(type: RiskType): void }) {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const { unit } = useOutletContext<UnitOutletContext>();
  const markers = useDashboardMatrix(tenantId, { unitType: unit.unitType, unitId: unit.id }, riskType);
  const matrix = useUnitMatrix(tenantId, unit.unitType, unit.id);
  const [openCell, setOpenCell] = useState<{ key: string; items: MatrixRiskMarker[] } | null>(null);
  const cells = markersByCell(markers.data?.risks ?? []);
  const typeLabel = t(`dashboard.riskType.${riskType}`);

  function renderCell(probability: number, impact: number) {
    const items = cells.get(`${probability}-${impact}`) ?? [];
    if (items.length === 0) return null;
    if (items.length <= MAX_IDS_IN_CELL) {
      return (
        <span className="matrix-cell__risks">
          {items.map((m) => (
            <Link key={m.riskId} to={`/u/${unit.id}/risks/${m.riskId}`} className="matrix-cell__risk" title={m.title}>
              {m.riskCode}
            </Link>
          ))}
        </span>
      );
    }
    return (
      <button
        type="button"
        className="button button--small matrix-cell__count"
        onClick={() => setOpenCell({ key: `P${probability}×I${impact}`, items })}
      >
        {t('dashboard.matrix.count', { count: items.length })}
      </button>
    );
  }

  return (
    <section className="panel dashboard-matrix" aria-labelledby="dashboard-matrix-title">
      <div className="panel__header">
        <h2 id="dashboard-matrix-title" className="panel__title">
          {t('dashboard.matrix.title', { type: typeLabel })}
        </h2>
      </div>
      <fieldset className="fieldset">
        <legend className="visually-hidden">{t('dashboard.matrix.typeLegend')}</legend>
        <div className="segmented" role="radiogroup" aria-label={t('dashboard.matrix.typeLegend')}>
          {RISK_TYPES.map((type) => (
            <label key={type} className="segmented__option">
              <input
                type="radio"
                name="dashboard-risk-type"
                value={type}
                checked={type === riskType}
                onChange={() => onSelectType(type)}
              />
              <span>{t(`dashboard.riskType.${type}`)}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {riskType === 'TARGET' ? (
        <div className="notice" role="note">
          <p>{t('dashboard.matrix.targetNote')}</p>
        </div>
      ) : null}
      {matrix.data && markers.data ? (
        <>
          <MatrixGrid
            matrix={matrix.data}
            caption={t('dashboard.matrix.caption', { type: typeLabel, count: markers.data.risks.length })}
            renderCell={renderCell}
          />
          {markers.data.risks.length === 0 ? <p className="panel__help">{t('dashboard.matrix.empty')}</p> : null}
        </>
      ) : (
        <QueryState query={markers.data ? matrix : markers} />
      )}
      {openCell ? (
        <Modal title={t('dashboard.matrix.cellTitle', { cell: openCell.key })} onClose={() => setOpenCell(null)}>
          <ul className="link-list">
            {openCell.items.map((m) => (
              <li key={m.riskId} className="link-list__item">
                <Link to={`/u/${unit.id}/risks/${m.riskId}`}>
                  {m.riskCode} · {m.title}
                </Link>
                <ZoneBadge color={m.color} />
              </li>
            ))}
          </ul>
          <div className="form-actions">
            <button type="button" className="button" onClick={() => setOpenCell(null)}>
              {t('common.close')}
            </button>
          </div>
        </Modal>
      ) : null}
    </section>
  );
}

function Bar({ value, total }: { value: number; total: number }) {
  const percent = total > 0 ? Math.round((value / total) * 100) : 0;
  return (
    <span className="bar" aria-hidden="true">
      <span className="bar__fill" style={{ inlineSize: `${percent}%` }} />
    </span>
  );
}

/** Farvefordeling (aktive), risikostatus inkl. Closed (DSH-011) og handlingsstatus. */
function Distributions({ summary, riskType }: { summary: DashboardSummary; riskType: RiskType }) {
  const { t } = useTranslation();
  const colorTotal = summary.colorDistribution.reduce((n, c) => n + c.count, 0);
  const statusTotal = summary.riskStatusDistribution.reduce((n, s) => n + s.count, 0);
  const actionTotal = summary.actionStatusDistribution.reduce((n, s) => n + s.count, 0);
  return (
    <div className="dashboard-distributions">
      <section className="panel" aria-labelledby="dist-color-title">
        <h2 id="dist-color-title" className="panel__title">
          {t('dashboard.distribution.color', { type: t(`dashboard.riskType.${riskType}`) })}
        </h2>
        <ul className="distribution">
          {summary.colorDistribution.map((c) => (
            <li key={c.color} className="distribution__row">
              <ZoneBadge color={c.color} />
              <Bar value={c.count} total={colorTotal} />
              <span className="distribution__count">{c.count}</span>
            </li>
          ))}
        </ul>
      </section>
      <section className="panel" aria-labelledby="dist-status-title">
        <h2 id="dist-status-title" className="panel__title">
          {t('dashboard.distribution.status')}
        </h2>
        <ul className="distribution">
          {summary.riskStatusDistribution.map((s) => (
            <li key={s.status} className="distribution__row">
              <StatusBadge status={s.status as RiskStatus} />
              <Bar value={s.count} total={statusTotal} />
              <span className="distribution__count">{s.count}</span>
            </li>
          ))}
        </ul>
      </section>
      <section className="panel" aria-labelledby="dist-action-title">
        <h2 id="dist-action-title" className="panel__title">
          {t('dashboard.distribution.actions')}
        </h2>
        <ul className="distribution">
          {summary.actionStatusDistribution.map((s) => (
            <li key={s.status} className="distribution__row">
              <Badge>{t(`action.status.${s.status}`)}</Badge>
              <Bar value={s.count} total={actionTotal} />
              <span className="distribution__count">{s.count}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function ActionsDuePanel() {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const due = useActionsDue(activeTenant?.id ?? '', { unitType: unit.unitType, unitId: unit.id });
  return (
    <section className="panel" aria-labelledby="actions-due-title">
      <h2 id="actions-due-title" className="panel__title">
        {t('dashboard.due.actionsTitle')}
      </h2>
      <p className="panel__help">{t('dashboard.due.actionsHelp')}</p>
      {due.isPending || due.error ? (
        <QueryState query={due} lines={2} />
      ) : due.data.length === 0 ? (
        <EmptyState title={t('dashboard.due.actionsEmpty')} body={t('dashboard.due.emptyBody')} />
      ) : (
        <ol className="due-list">
          {due.data.map((item) => (
            <li key={item.id} className={item.isOverdue ? 'due-list__item due-list__item--overdue' : 'due-list__item'}>
              <Link to={`/u/${unit.id}/risks/${item.riskId}/actions`} className="due-list__link">
                <span className="table__primary">{item.description}</span>
                <span className="table__secondary">
                  {item.riskCode} · {t(`action.status.${item.status}`)}
                  {item.responsible ? ` · ${item.responsible.displayName}` : ''}
                </span>
              </Link>
              <span className="due-list__date">
                {formatDate(item.deadline)}
                {item.isOverdue ? <span className="overdue-marker">{t('dashboard.due.overdue')}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function ReviewsDuePanel() {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const due = useReviewsDue(activeTenant?.id ?? '', { unitType: unit.unitType, unitId: unit.id });
  return (
    <section className="panel" aria-labelledby="reviews-due-title">
      <h2 id="reviews-due-title" className="panel__title">
        {t('dashboard.due.reviewsTitle')}
      </h2>
      <p className="panel__help">{t('dashboard.due.reviewsHelp')}</p>
      {due.isPending || due.error ? (
        <QueryState query={due} lines={2} />
      ) : due.data.length === 0 ? (
        <EmptyState title={t('dashboard.due.reviewsEmpty')} body={t('dashboard.due.emptyBody')} />
      ) : (
        <ol className="due-list">
          {due.data.map((item) => (
            <li key={item.riskId} className={item.isOverdue ? 'due-list__item due-list__item--overdue' : 'due-list__item'}>
              <Link to={`/u/${unit.id}/risks/${item.riskId}`} className="due-list__link">
                <span className="table__primary">
                  {item.riskCode} · {item.title}
                </span>
                <span className="table__secondary">
                  {item.lastAssessedAt
                    ? t('dashboard.due.lastAssessed', { date: formatDate(item.lastAssessedAt) })
                    : t('dashboard.due.neverAssessed')}
                </span>
              </Link>
              <span className="due-list__date">
                {formatDate(item.nextReviewDate)}
                {item.isOverdue ? <span className="overdue-marker">{t('dashboard.due.overdue')}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
