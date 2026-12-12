import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { Badge } from '../../components/Badge';
import { EmptyState } from '../../components/EmptyState';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { hasQueryState } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import { programOf, useUnits, type Unit } from './api';

function matches(unit: Unit, term: string): boolean {
  const needle = term.trim().toLocaleLowerCase();
  return !needle || unit.name.toLocaleLowerCase().includes(needle) || unit.code.toLocaleLowerCase().includes(needle);
}

/**
 * UX-003 Enhedsvalg: søgning på navn og kode, sektioner for Program og Projekt, projektets
 * programtilknytning og »Opret program eller projekt« for virksomhedsadministrator.
 * F4-04 (accepteret MVP-adfærd, lukket 2026-12-12): brugerens rolle i enheden vises ikke (ikke i 04 Program/Project).
 */
export function SelectUnitPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { activeTenant, activeUnitId, setActiveUnit } = useSession();
  const units = useUnits(activeTenant?.id);
  const [search, setSearch] = useState('');
  const isTenantAdmin = activeTenant?.tenantRole === 'TENANT_ADMIN';

  const filtered = useMemo(
    () => ({
      programs: (units.data?.programs ?? []).filter((u) => matches(u, search)),
      projects: (units.data?.projects ?? []).filter((u) => matches(u, search)),
    }),
    [units.data, search],
  );

  const createAction = isTenantAdmin ? (
    <Link className="button button--primary" to="/admin/units?create=1">
      {t('unit.select.create')}
    </Link>
  ) : null;

  const header = (
    <PageHeader
      title={t('unit.select.title')}
      help={t('unit.select.help')}
      breadcrumb={activeTenant ? [activeTenant.name] : undefined}
      actions={createAction}
    />
  );

  if (hasQueryState(units)) {
    return (
      <>
        {header}
        <QueryState query={units} />
      </>
    );
  }

  const total = (units.data?.programs.length ?? 0) + (units.data?.projects.length ?? 0);
  if (total === 0) {
    return (
      <>
        {header}
        <EmptyState
          title={t(isTenantAdmin ? 'unit.select.emptyAdmin.title' : 'unit.select.empty.title')}
          body={t(isTenantAdmin ? 'unit.select.emptyAdmin.body' : 'unit.select.empty.body')}
          action={createAction}
        />
      </>
    );
  }

  function choose(unit: Unit) {
    setActiveUnit(unit.id);
    navigate(`/u/${unit.id}/dashboard`);
  }

  const noResults = filtered.programs.length + filtered.projects.length === 0;
  return (
    <>
      {header}
      <div className="toolbar" role="search">
        <div className="field">
          <label className="field__label" htmlFor="unit-search">
            {t('unit.select.search')}
          </label>
          <input
            id="unit-search"
            className="input"
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
      </div>
      {noResults ? (
        <EmptyState
          title={t('unit.select.noResults.title')}
          body={t('unit.select.noResults.body')}
          action={
            <button type="button" className="button" onClick={() => setSearch('')}>
              {t('unit.select.noResults.clear')}
            </button>
          }
        />
      ) : (
        <>
          <UnitSection
            title={t('unit.select.programs')}
            units={filtered.programs}
            activeUnitId={activeUnitId}
            onChoose={choose}
          />
          <UnitSection
            title={t('unit.select.projects')}
            units={filtered.projects}
            activeUnitId={activeUnitId}
            onChoose={choose}
          />
        </>
      )}
    </>
  );
}

function UnitSection({
  title,
  units,
  activeUnitId,
  onChoose,
}: {
  title: string;
  units: Unit[];
  activeUnitId: string | null;
  onChoose(unit: Unit): void;
}) {
  const { t } = useTranslation();
  if (units.length === 0) return null;
  return (
    <section aria-label={title}>
      <h2 className="section-title">{title}</h2>
      <ul className="card-list">
        {units.map((unit) => {
          const program = programOf(unit);
          return (
            <li key={unit.id}>
              <button
                type="button"
                className="card card--action"
                aria-current={unit.id === activeUnitId ? 'true' : undefined}
                onClick={() => onChoose(unit)}
              >
                <span className="card__badges">
                  <Badge tone="strong">{t(`unit.type.${unit.unitType}`)}</Badge>
                  {unit.isActive ? null : <Badge tone="muted">{t('common.inactive')}</Badge>}
                </span>
                <span className="card__title">{unit.name}</span>
                <span className="card__meta">
                  {t('unit.field.code')}: {unit.code}
                </span>
                {program ? (
                  <span className="card__meta">
                    {t('unit.field.program')}: {program.name}
                  </span>
                ) : null}
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
