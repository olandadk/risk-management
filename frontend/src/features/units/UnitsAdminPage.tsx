import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { Badge } from '../../components/Badge';
import { EmptyState } from '../../components/EmptyState';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { hasQueryState } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import { useTenantMembers } from '../members/api';
import { findUnit, programOf, useUnits, type Unit } from './api';
import { CreateUnitDialog, EditUnitDialog } from './UnitFormDialogs';

/**
 * UX-017 Programmer og projekter (virksomhedsadministrator). Liste med type, navn, kode,
 * eventuelt program og status.
 * F4-04 (accepteret MVP-adfærd, lukket 2026-12-12): kolonnerne »administrator« og »medlemsantal« vises ikke, fordi 04
 * Program/Project ikke indeholder dem.
 */
export function UnitsAdminPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const units = useUnits(tenantId);
  const members = useTenantMembers(tenantId);
  const [params, setParams] = useSearchParams();
  const [editing, setEditing] = useState<Unit | null>(null);
  const creating = params.get('create') === '1';

  function setCreating(open: boolean) {
    const next = new URLSearchParams(params);
    if (open) next.set('create', '1');
    else next.delete('create');
    setParams(next, { replace: true });
  }

  const header = (
    <PageHeader
      title={t('unit.admin.title')}
      help={t('unit.admin.help')}
      breadcrumb={[activeTenant?.name]}
      actions={
        <button type="button" className="button button--primary" onClick={() => setCreating(true)}>
          {t('unit.select.create')}
        </button>
      }
    />
  );

  const all: Unit[] = [...(units.data?.programs ?? []), ...(units.data?.projects ?? [])];
  const people = (members.data ?? []).filter((m) => m.isActive).map((m) => m.user);

  return (
    <>
      {header}
      {hasQueryState(units) ? (
        <QueryState query={units} />
      ) : all.length === 0 ? (
        <EmptyState title={t('unit.select.emptyAdmin.title')} body={t('unit.select.emptyAdmin.body')} />
      ) : (
        <section className="panel" aria-labelledby="units-table-title">
          <div className="panel__header">
            <h2 id="units-table-title" className="panel__title">
              {t('unit.admin.listTitle', { count: all.length })}
            </h2>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t('unit.field.type')}</th>
                  <th scope="col">{t('unit.field.name')}</th>
                  <th scope="col">{t('unit.field.code')}</th>
                  <th scope="col">{t('unit.field.program')}</th>
                  <th scope="col">{t('common.status')}</th>
                  <th scope="col">
                    <span className="visually-hidden">{t('common.actions')}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {all.map((unit) => (
                  <tr key={unit.id}>
                    <td>
                      <Badge tone="strong">{t(`unit.type.${unit.unitType}`)}</Badge>
                    </td>
                    <td className="table__primary">{unit.name}</td>
                    <td>{unit.code}</td>
                    <td>{programOf(unit)?.name ?? '–'}</td>
                    <td>
                      <Badge tone={unit.isActive ? 'neutral' : 'muted'}>
                        {t(unit.isActive ? 'common.active' : 'common.inactive')}
                      </Badge>
                    </td>
                    <td>
                      <div className="table__actions">
                        <button
                          type="button"
                          className="button button--small"
                          aria-label={t('unit.edit.action', { name: unit.name })}
                          onClick={() => setEditing(unit)}
                        >
                          {t('common.edit')}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {creating ? (
        <CreateUnitDialog
          tenantId={tenantId}
          programs={units.data?.programs ?? []}
          people={people}
          onClose={() => setCreating(false)}
        />
      ) : null}
      {editing ? (
        <EditUnitDialog
          tenantId={tenantId}
          unit={editing}
          programs={units.data?.programs ?? []}
          onReload={async () => findUnit((await units.refetch()).data, editing.id)}
          onClose={() => setEditing(null)}
        />
      ) : null}
    </>
  );
}
