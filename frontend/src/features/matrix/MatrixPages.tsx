import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useOutletContext } from 'react-router';
import { useIdempotencyKey } from '../../api/forms';
import { Badge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { useFeedback } from '../../components/feedback';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { hasQueryState, mutationMessage } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import { useAdminCapabilities } from '../members/permissions';
import type { UnitOutletContext } from '../units/UnitLayout';
import {
  toCreate,
  useChangeUnitMatrix,
  usePublishTenantMatrix,
  useTenantMatrix,
  useUnitMatrix,
  type MatrixVersion,
} from './api';
import { MatrixEditor } from './MatrixEditor';
import { MatrixGrid } from './MatrixGrid';

function VersionMeta({ matrix }: { matrix: MatrixVersion }) {
  const { t, i18n } = useTranslation();
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' }).format(new Date(matrix.effectiveFrom));
  return (
    <p className="matrix-meta">
      <Badge tone="strong">{t('matrix.version', { number: matrix.versionNumber })}</Badge>{' '}
      <Badge>{t(`matrix.scope.${matrix.scope}`)}</Badge>{' '}
      <span>
        {matrix.createdBy
          ? t('matrix.publishedBy', { date, name: matrix.createdBy.displayName })
          : t('matrix.published', { date })}
      </span>
    </p>
  );
}

/** UX-021 tenantstandard (`/admin/matrix`): kun virksomhedsadministrator (MAT-016). */
export function TenantMatrixPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { notify } = useFeedback();
  const tenantId = activeTenant?.id ?? '';
  const matrix = useTenantMatrix(tenantId);
  const publish = usePublishTenantMatrix(tenantId);
  const idempotency = useIdempotencyKey();
  const [editing, setEditing] = useState(false);

  return (
    <>
      <PageHeader
        title={t('matrix.tenant.title')}
        help={t('matrix.tenant.help')}
        breadcrumb={[activeTenant?.name]}
        actions={
          matrix.data && !editing ? (
            <button type="button" className="button button--primary" onClick={() => setEditing(true)}>
              {t('matrix.edit')}
            </button>
          ) : null
        }
      />
      {hasQueryState(matrix) || !matrix.data ? (
        <QueryState query={matrix} />
      ) : editing ? (
        <MatrixEditor
          key={matrix.data.id}
          source={matrix.data}
          pending={publish.isPending}
          error={publish.error}
          onCancel={() => {
            publish.reset();
            setEditing(false);
          }}
          onPublish={(draft) => {
            publish.mutate(
              { body: toCreate(draft), idempotencyKey: idempotency.key },
              {
                onSuccess: () => {
                  idempotency.renew();
                  notify(t('matrix.publish.done'));
                  setEditing(false);
                },
              },
            );
          }}
        />
      ) : (
        <section className="panel" aria-labelledby="tenant-matrix-title">
          <div className="panel__header">
            <h2 id="tenant-matrix-title" className="panel__title">
              {t('matrix.current')}
            </h2>
          </div>
          <VersionMeta matrix={matrix.data} />
          <MatrixGrid matrix={matrix.data} caption={t('matrix.tenant.title')} />
        </section>
      )}
    </>
  );
}

/**
 * UX-021 enhedskontekst (`/u/:unitId/settings/matrix`, flow 8.9): arver tenantstandard
 * (read-only + »Opret lokal kopi«) eller bruger lokal matrix (redigering + »Vend tilbage«).
 */
export function UnitMatrixPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { notify } = useFeedback();
  const { unit } = useOutletContext<UnitOutletContext>();
  const tenantId = activeTenant?.id ?? '';
  const { mayAdministerUnitMembers: mayManage } = useAdminCapabilities();
  const matrix = useUnitMatrix(tenantId, unit.unitType, unit.id);
  const change = useChangeUnitMatrix(tenantId, unit.unitType, unit.id);
  const idempotency = useIdempotencyKey();
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState<'copy' | 'return' | null>(null);

  function run(command: Parameters<typeof change.mutate>[0]['command'], message: string) {
    change.mutate(
      { command, idempotencyKey: idempotency.key },
      {
        onSuccess: () => {
          idempotency.renew();
          notify(message);
          setConfirm(null);
          setEditing(false);
        },
      },
    );
  }

  function close() {
    change.reset();
    setConfirm(null);
  }

  const data = matrix.data;
  const inherits = data?.inheritsTenantDefault ?? data?.scope === 'TENANT';
  const action =
    data && mayManage && !editing ? (
      inherits ? (
        <button type="button" className="button button--primary" onClick={() => setConfirm('copy')}>
          {t('matrix.unit.createCopy')}
        </button>
      ) : (
        <>
          <button type="button" className="button button--primary" onClick={() => setEditing(true)}>
            {t('matrix.edit')}
          </button>
          <button type="button" className="button" onClick={() => setConfirm('return')}>
            {t('matrix.unit.returnToDefault')}
          </button>
        </>
      )
    ) : null;

  return (
    <>
      <PageHeader
        title={t('matrix.unit.title')}
        help={t('matrix.unit.help', { unit: unit.name })}
        breadcrumb={[activeTenant?.name, unit.name]}
        actions={action}
      />
      {hasQueryState(matrix) || !data ? (
        <QueryState query={matrix} />
      ) : editing ? (
        <MatrixEditor
          key={data.id}
          source={data}
          pending={change.isPending}
          error={change.error}
          onCancel={() => {
            change.reset();
            setEditing(false);
          }}
          onPublish={(draft) =>
            run({ mode: 'CREATE_LOCAL_COPY', matrix: toCreate(draft) }, t('matrix.publish.done'))
          }
        />
      ) : (
        <section className="panel" aria-labelledby="unit-matrix-title">
          <div className="panel__header">
            <h2 id="unit-matrix-title" className="panel__title">
              {t(inherits ? 'matrix.unit.inherits' : 'matrix.unit.local')}
            </h2>
          </div>
          <p className="panel__help">{t(inherits ? 'matrix.unit.inheritsHelp' : 'matrix.unit.localHelp')}</p>
          <VersionMeta matrix={data} />
          <MatrixGrid matrix={data} caption={t('matrix.unit.title')} />
        </section>
      )}
      {confirm === 'copy' ? (
        <ConfirmDialog
          title={t('matrix.unit.createCopy')}
          description={t('matrix.unit.createCopyBody', { unit: unit.name })}
          confirmLabel={t('matrix.unit.createCopy')}
          pending={change.isPending}
          error={change.error ? mutationMessage(change.error, t, 'matrix.conflict.copy') : null}
          onConfirm={() => run({ mode: 'CREATE_LOCAL_COPY' }, t('matrix.unit.copyDone'))}
          onCancel={close}
        />
      ) : null}
      {confirm === 'return' ? (
        <ConfirmDialog
          title={t('matrix.unit.returnToDefault')}
          description={t('matrix.unit.returnBody', { unit: unit.name })}
          confirmLabel={t('matrix.unit.returnToDefault')}
          pending={change.isPending}
          error={change.error ? mutationMessage(change.error, t, 'matrix.conflict.return') : null}
          onConfirm={() => run({ mode: 'RETURN_TO_TENANT_DEFAULT' }, t('matrix.unit.returnDone'))}
          onCancel={close}
        />
      ) : null}
    </>
  );
}
