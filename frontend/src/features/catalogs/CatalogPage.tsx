import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useOutletContext, useParams } from 'react-router';
import { Badge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { EmptyState } from '../../components/EmptyState';
import { useFeedback } from '../../components/feedback';
import { NotFoundState } from '../../components/NotFoundState';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { hasQueryState, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import { useAdminCapabilities } from '../members/permissions';
import type { UnitOutletContext } from '../units/UnitLayout';
import { useCatalog, useUpdateCatalogItem, type CatalogItem, type CatalogKind, type CatalogScope } from './api';
import { CatalogFormDialog } from './CatalogDialogs';

type Action = { kind: 'create' } | { kind: 'edit' | 'toggle'; item: CatalogItem } | null;

function isKind(value: string | undefined): value is CatalogKind {
  return value === 'objectives' || value === 'categories';
}

/** `/admin/catalogs/:type` – fælles kataloger (05 §4.3, UX-019/UX-020). */
export function TenantCatalogPage() {
  const { type } = useParams();
  if (!isKind(type)) return <NotFoundState />;
  return <CatalogView key={type} kind={type} scope={{ type: 'tenant' }} mayEdit={() => true} />;
}

/**
 * Fælles katalog indlejret i opsætningsguiden (UX-022 trin 5–6, F5-11): samme visning og
 * dialoger som `/admin/catalogs/:type`, men med H2 under guidens H1.
 */
export function TenantCatalogSection({ kind }: { kind: CatalogKind }) {
  return <CatalogView key={kind} kind={kind} scope={{ type: 'tenant' }} mayEdit={() => true} embedded />;
}

/** `/u/:unitId/settings/objectives|categories` – fælles + lokale værdier (F5-06). */
export function UnitCatalogPage({ kind }: { kind: CatalogKind }) {
  const { unit } = useOutletContext<UnitOutletContext>();
  const { mayAdministerUnitMembers } = useAdminCapabilities();
  // Fælles værdier redigeres kun under tenantadministration; lokale af enhedens administratorer.
  return (
    <CatalogView
      key={`${kind}-${unit.id}`}
      kind={kind}
      scope={{ type: 'unit', unitType: unit.unitType, unitId: unit.id }}
      unitName={unit.name}
      canCreate={mayAdministerUnitMembers}
      mayEdit={(item) => mayAdministerUnitMembers && item.scopeType !== 'TENANT'}
    />
  );
}

interface CatalogViewProps {
  kind: CatalogKind;
  scope: CatalogScope;
  unitName?: string;
  canCreate?: boolean;
  mayEdit(item: CatalogItem): boolean;
  /** Indlejret i en anden side: sektionsoverskrift (H2) i stedet for sideheader (H1). */
  embedded?: boolean;
}

function CatalogView({ kind, scope, unitName, canCreate = true, mayEdit, embedded = false }: CatalogViewProps) {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { notify } = useFeedback();
  const tenantId = activeTenant?.id ?? '';
  const items = useCatalog(tenantId, kind, scope);
  const update = useUpdateCatalogItem(tenantId, kind);
  const [action, setAction] = useState<Action>(null);
  const local = scope.type === 'unit';
  const parentsQuery = useCatalog(tenantId, 'categories', { type: 'tenant' }, { enabled: kind === 'categories' && local });
  const parents = kind === 'categories' && local ? (parentsQuery.data ?? []).filter((c) => c.isActive) : [];
  const names = new Map((parentsQuery.data ?? []).map((c) => [c.id, c.name]));
  const showActions = (items.data ?? []).some(mayEdit);

  function close() {
    update.reset();
    setAction(null);
  }

  async function toggle(item: CatalogItem) {
    try {
      await update.mutateAsync({ item, body: { isActive: !item.isActive } });
      notify(t(item.isActive ? 'catalog.deactivated' : 'catalog.activated', { name: item.name }));
      close();
    } catch {
      // Fejlen vises i dialogen.
    }
  }

  // Overskriftsniveauer uden spring (05 §12): H1 side → H2 liste; i guiden H1 → H2 trin → H3 liste.
  const ListHeading = embedded ? 'h3' : 'h2';
  const createButton = canCreate ? (
    <button type="button" className="button button--primary" onClick={() => setAction({ kind: 'create' })}>
      {t(`catalog.${kind}.create`)}
    </button>
  ) : null;

  return (
    <>
      {embedded ? (
        <div className="section-header">
          <p className="panel__help">{t(`catalog.${kind}.help`)}</p>
          {createButton}
        </div>
      ) : (
        <PageHeader
          title={t(`catalog.${kind}.${local ? 'unitTitle' : 'tenantTitle'}`)}
          help={t(`catalog.${kind}.help`)}
          breadcrumb={local ? [activeTenant?.name, unitName] : [activeTenant?.name]}
          actions={createButton}
        />
      )}
      {hasQueryState(items) ? (
        <QueryState query={items} />
      ) : (items.data ?? []).length === 0 ? (
        <EmptyState title={t(`catalog.${kind}.empty`)} body={t(`catalog.${kind}.emptyBody`)} />
      ) : (
        <section className="panel" aria-labelledby="catalog-title">
          <div className="panel__header">
            <ListHeading id="catalog-title" className="panel__title">
              {t('catalog.listTitle', { count: items.data?.length ?? 0 })}
            </ListHeading>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t('catalog.field.name')}</th>
                  <th scope="col">{t('catalog.field.scope')}</th>
                  {kind === 'categories' && local ? <th scope="col">{t('catalog.field.parent')}</th> : null}
                  <th scope="col">{t('common.status')}</th>
                  {showActions ? (
                    <th scope="col">
                      <span className="visually-hidden">{t('common.actions')}</span>
                    </th>
                  ) : null}
                </tr>
              </thead>
              <tbody>
                {(items.data ?? []).map((item) => (
                  <tr key={item.id}>
                    <td>
                      <span className="table__primary">{item.name}</span>
                      {item.description ? <span className="table__secondary">{item.description}</span> : null}
                    </td>
                    <td>
                      <Badge tone={item.scopeType === 'TENANT' ? 'neutral' : 'strong'}>
                        {t(item.scopeType === 'TENANT' ? 'catalog.scope.tenant' : 'catalog.scope.local')}
                      </Badge>
                    </td>
                    {kind === 'categories' && local ? (
                      <td>{item.parentTenantCategoryId ? (names.get(item.parentTenantCategoryId) ?? '–') : '–'}</td>
                    ) : null}
                    <td>
                      <Badge tone={item.isActive ? 'neutral' : 'muted'}>
                        {t(item.isActive ? 'common.active' : 'common.inactive')}
                      </Badge>
                    </td>
                    {showActions ? (
                      <td>
                        {mayEdit(item) ? (
                          <div className="table__actions">
                            <button
                              type="button"
                              className="button button--small"
                              aria-label={t('catalog.editFor', { name: item.name })}
                              onClick={() => setAction({ kind: 'edit', item })}
                            >
                              {t('common.edit')}
                            </button>
                            <button
                              type="button"
                              className={item.isActive ? 'button button--small button--danger' : 'button button--small'}
                              aria-label={t(item.isActive ? 'catalog.deactivateFor' : 'catalog.activateFor', {
                                name: item.name,
                              })}
                              onClick={() => setAction({ kind: 'toggle', item })}
                            >
                              {t(item.isActive ? 'catalog.deactivate' : 'catalog.activate')}
                            </button>
                          </div>
                        ) : null}
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {action?.kind === 'create' || action?.kind === 'edit' ? (
        <CatalogFormDialog
          tenantId={tenantId}
          kind={kind}
          scope={scope}
          item={action.kind === 'edit' ? action.item : undefined}
          parents={parents}
          onReload={() => void items.refetch()}
          onClose={close}
        />
      ) : null}
      {action?.kind === 'toggle' ? (
        <ConfirmDialog
          title={t(action.item.isActive ? 'catalog.deactivateTitle' : 'catalog.activateTitle')}
          description={t(action.item.isActive ? 'catalog.deactivateBody' : 'catalog.activateBody', {
            name: action.item.name,
          })}
          confirmLabel={t(action.item.isActive ? 'catalog.deactivate' : 'catalog.activate')}
          pending={update.isPending}
          error={
            update.error
              ? isPreconditionFailed(update.error)
                ? t('concurrency.message')
                : mutationMessage(update.error, t, 'catalog.conflict.name')
              : null
          }
          onConfirm={() => void toggle(action.item)}
          onCancel={close}
        />
      ) : null}
    </>
  );
}
