import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useOutletContext, useSearchParams } from 'react-router';
import { EmptyState } from '../../components/EmptyState';
import { Badge } from '../../components/Badge';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import type { UnitOutletContext } from '../units/UnitLayout';
import { useLinkedAssessment } from '../assessments/api';
import {
  RISK_STATUSES,
  useRegisterRisks,
  type RegisterKind,
  type RegisterQuery,
  type RegisterSort,
  type RiskStatus,
  type RiskSummary,
} from './api';
import { TrashDialog } from './RiskDialogs';
import { useFormatDate } from './helpers';
import { ScoreCell, StatusBadge } from './RiskBadges';

const PAGE_SIZE = 25;

type Column = { key: string; sort?: RegisterSort };

const COLUMNS: Record<RegisterKind, Column[]> = {
  owned: [
    { key: 'riskCode', sort: 'riskCode' },
    { key: 'title', sort: 'title' },
    { key: 'objective' },
    { key: 'category' },
    { key: 'residual', sort: 'residualScore' },
    { key: 'status', sort: 'status' },
    { key: 'owner' },
    { key: 'nextReview', sort: 'nextReviewDate' },
  ],
  // UX-006 (F7-11: »Næste lokale revurdering« er fjernet fra 05).
  linked: [
    { key: 'riskCode', sort: 'riskCode' },
    { key: 'title', sort: 'title' },
    { key: 'ownerUnit' },
    { key: 'commonResidual', sort: 'residualScore' },
    { key: 'localAssessment' },
    { key: 'status', sort: 'status' },
  ],
};

function isStatus(value: string | null): value is RiskStatus {
  return value !== null && (RISK_STATUSES as readonly string[]).includes(value);
}

function isSort(value: string | null): value is RegisterSort {
  return [...COLUMNS.owned, ...COLUMNS.linked].some((c) => c.sort === value) || value === 'updatedAt';
}

/**
 * `/u/:unitId/risks` (UX-005/UX-006, REG-001–REG-009). Fanerne »Egne« og »Tilknyttede risici« er
 * adskilte (REG-008, LNK-011); tilknyttede risici tælles kun hos ejeren (LNK-006). Søgning, filter,
 * sortering og cursor ligger i URL'en; al filtrering sker i API'et. Ingen inline-redigering.
 */
export function RiskRegisterPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') === 'linked' ? 'linked' : 'owned';

  function selectTab(next: 'owned' | 'linked') {
    setParams(next === 'owned' ? {} : { tab: next });
  }

  return (
    <>
      <PageHeader
        title={t('risk.register.title')}
        breadcrumb={[activeTenant?.name, unit.name]}
        actions={
          <>
            <Link className="button button--primary" to={`/u/${unit.id}/risks/new`}>
              {t('risk.register.create')}
            </Link>
            <Link className="button" to={`/u/${unit.id}/imports/new`}>
              {t('risk.register.import')}
            </Link>
            <Link className="button" to={`/u/${unit.id}/reports`}>
              {t('risk.register.report')}
            </Link>
          </>
        }
      />
      <div className="tabs" role="tablist" aria-label={t('risk.register.tabs')}>
        {(['owned', 'linked'] as const).map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`tab-${key}`}
            aria-selected={tab === key}
            aria-controls={`panel-${key}`}
            className={tab === key ? 'tabs__tab tabs__tab--active' : 'tabs__tab'}
            onClick={() => selectTab(key)}
          >
            {t(`risk.register.tab.${key}`)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        <RiskList key={tab} kind={tab} />
      </div>
    </>
  );
}

function RiskList({ kind }: { kind: RegisterKind }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const { unit } = useOutletContext<UnitOutletContext>();
  const [params, setParams] = useSearchParams();
  const [searchText, setSearchText] = useState(params.get('search') ?? '');
  const [trashing, setTrashing] = useState<RiskSummary | null>(null);

  const status = params.get('status');
  const sortParam = params.get('sort');
  const query: RegisterQuery = {
    limit: PAGE_SIZE,
    sort: isSort(sortParam) ? sortParam : 'riskCode',
    direction: params.get('direction') === 'desc' ? 'desc' : 'asc',
    ...(params.get('search') ? { search: params.get('search') ?? undefined } : {}),
    ...(isStatus(status) ? { status } : {}),
    ...(params.get('cursor') ? { cursor: params.get('cursor') ?? undefined } : {}),
  };
  const risks = useRegisterRisks(tenantId, kind, { unitType: unit.unitType, unitId: unit.id }, query);
  const columns = COLUMNS[kind];

  function update(changes: Record<string, string | null>, keepCursor = false) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!keepCursor) next.delete('cursor');
    setParams(next);
  }

  function onSearch(event: FormEvent) {
    event.preventDefault();
    update({ search: searchText.trim() || null });
  }

  function toggleSort(sort: RegisterSort) {
    const same = query.sort === sort;
    update({ sort, direction: same && query.direction === 'asc' ? 'desc' : 'asc' });
  }

  const items = risks.data?.items ?? [];
  const filtered = Boolean(query.search || query.status);

  return (
    <>
      <form className="toolbar" role="search" onSubmit={onSearch}>
        <div className="field">
          <label className="field__label" htmlFor="risk-search">
            {t('risk.register.search')}
          </label>
          <input
            id="risk-search"
            className="input"
            type="search"
            maxLength={200}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
          />
        </div>
        <button type="submit" className="button">
          {t('risk.register.searchButton')}
        </button>
        <div className="field">
          <label className="field__label" htmlFor="risk-status-filter">
            {t('risk.register.statusFilter')}
          </label>
          <select
            id="risk-status-filter"
            className="select"
            value={query.status ?? ''}
            onChange={(e) => update({ status: e.target.value || null })}
          >
            <option value="">{t('risk.register.allStatuses')}</option>
            {RISK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`risk.status.${s}`)}
              </option>
            ))}
          </select>
        </div>
        {risks.isFetching && !risks.isPending ? (
          <span className="table__secondary" role="status">
            {t('state.loading')}
          </span>
        ) : null}
      </form>
      {risks.isPending || (risks.error && !risks.data) ? (
        <QueryState query={risks} />
      ) : items.length === 0 ? (
        filtered ? (
          <EmptyState
            title={t('risk.register.noResults')}
            body={t('risk.register.noResultsBody')}
            action={
              <button
                type="button"
                className="button"
                onClick={() => {
                  setSearchText('');
                  update({ search: null, status: null });
                }}
              >
                {t('risk.register.clearSearch')}
              </button>
            }
          />
        ) : (
          <EmptyState
            title={t(kind === 'owned' ? 'risk.register.empty' : 'risk.register.linkedEmpty')}
            body={t(kind === 'owned' ? 'risk.register.emptyBody' : 'risk.register.linkedEmptyBody')}
          />
        )
      ) : (
        <section className="panel" aria-labelledby="register-title">
          <div className="panel__header">
            <h2 id="register-title" className="panel__title">
              {t(`risk.register.tab.${kind}`)}
            </h2>
          </div>
          <div className="table-wrap">
            <table className="table table--clickable">
              <thead>
                <tr>
                  {columns.map((column) => (
                    <th
                      key={column.key}
                      scope="col"
                      aria-sort={
                        column.sort && column.sort === query.sort
                          ? query.direction === 'desc'
                            ? 'descending'
                            : 'ascending'
                          : undefined
                      }
                    >
                      {column.sort ? (
                        <button type="button" className="button button--ghost button--small" onClick={() => toggleSort(column.sort as RegisterSort)}>
                          {t(`risk.column.${column.key}`)}
                        </button>
                      ) : (
                        t(`risk.column.${column.key}`)
                      )}
                    </th>
                  ))}
                  {kind === 'owned' ? (
                    <th scope="col">
                      <span className="visually-hidden">{t('common.actions')}</span>
                    </th>
                  ) : null}
                </tr>
              </thead>
              <tbody>
                {items.map((risk) =>
                  kind === 'owned' ? (
                    <tr key={risk.id} onClick={() => navigate(`/u/${unit.id}/risks/${risk.id}`)}>
                      <td>
                        <Link to={`/u/${unit.id}/risks/${risk.id}`} onClick={(e) => e.stopPropagation()}>
                          {risk.riskCode}
                        </Link>
                      </td>
                      <td>
                        <span className="table__primary">{risk.title}</span>
                      </td>
                      <td>{risk.objective?.name ?? '–'}</td>
                      <td>{risk.category?.name ?? '–'}</td>
                      <td>
                        {/* Kladder efterligner ikke en aktiv vurdering (05 §7.5). */}
                        {risk.isDraft && !risk.residual ? '–' : <ScoreCell rating={risk.residual} />}
                      </td>
                      <td>
                        <StatusBadge status={risk.status} />
                      </td>
                      <td>{risk.owner?.displayName ?? '–'}</td>
                      <td>
                        {formatDate(risk.nextReviewDate)}
                        {risk.isReviewOverdue ? <span className="table__secondary">{t('risk.overdue')}</span> : null}
                      </td>
                      <td>
                        <div className="table__actions">
                          <button
                            type="button"
                            className="button button--small"
                            onClick={(e) => {
                              e.stopPropagation();
                              setTrashing(risk);
                            }}
                          >
                            {t('risk.action.trash')}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ) : (
                    <LinkedRow key={risk.id} risk={risk} onOpen={() => navigate(`/u/${unit.id}/risks/${risk.id}`)} />
                  ),
                )}
              </tbody>
            </table>
          </div>
          <div className="form-actions">
            {query.cursor ? (
              <button type="button" className="button" onClick={() => update({ cursor: null })}>
                {t('risk.register.firstPage')}
              </button>
            ) : null}
            {risks.data?.meta.hasMore && risks.data.meta.nextCursor ? (
              <button
                type="button"
                className="button"
                onClick={() => update({ cursor: risks.data?.meta.nextCursor ?? null }, true)}
              >
                {t('risk.register.nextPage')}
              </button>
            ) : null}
          </div>
        </section>
      )}
      {trashing ? <TrashDialog risk={trashing} onClose={() => setTrashing(null)} /> : null}
    </>
  );
}

/** Række i »Tilknyttede risici« (UX-006): fælles Residual og enhedens egen lokale vurdering. */
function LinkedRow({ risk, onOpen }: { risk: RiskSummary; onOpen(): void }) {
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const local = useLinkedAssessment(activeTenant?.id ?? '', risk.id, unit.unitType, unit.id);
  return (
    <tr onClick={onOpen}>
      <td>
        <Link to={`/u/${unit.id}/risks/${risk.id}`} onClick={(e) => e.stopPropagation()}>
          {risk.riskCode}
        </Link>
      </td>
      <td>
        <span className="table__primary">{risk.title}</span>
      </td>
      <td>
        <Badge>{risk.ownerUnit.name}</Badge>
      </td>
      <td>{risk.isDraft && !risk.residual ? '–' : <ScoreCell rating={risk.residual} />}</td>
      <td>
        {/* LNK-010: enhedens egen vurdering; ejerens kopieres aldrig (»Ikke vurderet«). */}
        {local.isPending ? '…' : <ScoreCell rating={local.data?.assessment?.residual} />}
      </td>
      <td>
        <StatusBadge status={risk.status} />
      </td>
    </tr>
  );
}
