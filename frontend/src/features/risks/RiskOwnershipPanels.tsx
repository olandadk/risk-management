import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { describedBy, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { Modal } from '../../components/Modal';
import { ConflictNotice } from '../../components/MutationError';
import { useSession } from '../../contexts/session';
import { useCatalog } from '../catalogs/api';
import { useUnits, type Unit } from '../units/api';
import { useCreateRiskLink, useDeleteRiskLink, useTransferRisk, type RiskDetail, type RiskUnitLink } from './api';

/** Aktive enheder, kalderen kan se (F4-05), sorteret efter kode. */
function useVisibleUnits(tenantId: string): Unit[] {
  const units = useUnits(tenantId);
  const all: Unit[] = [...(units.data?.programs ?? []), ...(units.data?.projects ?? [])];
  return all.filter((u) => u.isActive).sort((a, b) => a.code.localeCompare(b.code));
}

function unitLabel(unit: { code: string; name: string }): string {
  return `${unit.code} · ${unit.name}`;
}

/**
 * UX-008 »Tilknyttede enheder« (F7-13): vises for alle med læseadgang; kun ejerkonteksten kan
 * tilføje og fjerne (LNK-002). Fjernelse sletter ikke enhedens vurderinger (F7-03).
 */
export function LinkedUnitsPanel({ risk, editable }: { risk: RiskDetail; editable: boolean }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const units = useVisibleUnits(editable ? tenantId : '');
  const create = useCreateRiskLink(tenantId, risk.id);
  const remove = useDeleteRiskLink(tenantId, risk.id);
  const { key, renew } = useIdempotencyKey();
  const [unitId, setUnitId] = useState('');
  const [removing, setRemoving] = useState<RiskUnitLink | null>(null);
  const linkedIds = new Set(risk.linkedUnits.map((l) => l.unit.id));
  const candidates = units.filter((u) => u.id !== risk.ownerUnit.id && !linkedIds.has(u.id));
  const addError = fieldErrors(create.error).unitId ?? (create.error ? mutationMessage(create.error, t) : undefined);

  async function add(event: FormEvent) {
    event.preventDefault();
    const unit = candidates.find((u) => u.id === unitId);
    if (!unit) return;
    try {
      await create.mutateAsync({ unit: { unitType: unit.unitType, unitId: unit.id }, idempotencyKey: key });
      renew();
      setUnitId('');
      notify(t('risk.links.added', { unit: unit.name }));
    } catch {
      // Vises ved feltet.
    }
  }

  async function confirmRemove() {
    if (!removing) return;
    try {
      await remove.mutateAsync({ link: removing });
      notify(t('risk.links.removed', { unit: removing.unit.name }));
      setRemoving(null);
    } catch {
      // Vises i dialogen.
    }
  }

  return (
    <section className="panel" aria-labelledby="linked-units-title">
      <div className="panel__header">
        <h2 id="linked-units-title" className="panel__title">
          {t('risk.links.title')}
        </h2>
      </div>
      <p className="panel__help">{t('risk.links.help')}</p>
      {risk.linkedUnits.length === 0 ? (
        <p className="panel__help">{t('risk.links.none')}</p>
      ) : (
        <ul className="link-list">
          {risk.linkedUnits.map((link) => (
            <li key={link.id} className="link-list__item">
              <span>{unitLabel(link.unit)}</span>
              {editable ? (
                <button
                  type="button"
                  className="button button--small"
                  aria-label={`${t('risk.links.remove')}: ${link.unit.name}`}
                  onClick={() => setRemoving(link)}
                >
                  {t('risk.links.remove')}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {editable ? (
        candidates.length === 0 ? (
          <p className="panel__help">{t('risk.links.noCandidates')}</p>
        ) : (
          <form className="inline-form" onSubmit={add} noValidate>
            <Field id="link-unit" label={t('risk.links.unit')} error={addError}>
              <select
                id="link-unit"
                className="select"
                value={unitId}
                onChange={(e) => setUnitId(e.target.value)}
                {...describedBy('link-unit', { error: addError })}
              >
                <option value="">{t('risk.notSelected')}</option>
                {candidates.map((u) => (
                  <option key={u.id} value={u.id}>
                    {unitLabel(u)}
                  </option>
                ))}
              </select>
            </Field>
            <button type="submit" className="button" disabled={!unitId || create.isPending}>
              {t('risk.links.add')}
            </button>
          </form>
        )
      ) : null}
      {removing ? (
        <ConfirmDialog
          title={t('risk.links.removeTitle')}
          description={t('risk.links.removeBody', { unit: removing.unit.name })}
          confirmLabel={t('risk.links.remove')}
          pending={remove.isPending}
          error={remove.error ? mutationMessage(remove.error, t) : null}
          onConfirm={() => void confirmRemove()}
          onCancel={() => {
            remove.reset();
            setRemoving(null);
          }}
        />
      ) : null}
    </section>
  );
}

/**
 * RSK-027 (F7-04, F7-17): overfør ejerskab. Objective og kategori vælges for den nye ejer, fordi
 * lokale katalogværdier ikke følger med. En aktiv risiko kræver, at den nye ejer selv har vurderet.
 */
export function TransferDialog({ risk, onClose, onDone }: { risk: RiskDetail; onClose(): void; onDone(unit: Unit): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const units = useVisibleUnits(tenantId).filter((u) => u.id !== risk.ownerUnit.id);
  const transfer = useTransferRisk(tenantId);
  const { key, renew } = useIdempotencyKey();
  const [values, setValues] = useState({
    newOwnerUnitId: '',
    objectiveId: risk.objective?.scopeType === 'TENANT' ? risk.objective.id : '',
    categoryId: risk.category?.scopeType === 'TENANT' ? risk.category.id : '',
    reason: '',
  });
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});
  const [submitCount, setSubmitCount] = useState(0);
  const target = units.find((u) => u.id === values.newOwnerUnitId);
  const scope = target
    ? { type: 'unit' as const, unitType: target.unitType, unitId: target.id }
    : { type: 'tenant' as const };
  const objectives = useCatalog(tenantId, 'objectives', scope, { enabled: Boolean(target) });
  const categories = useCatalog(tenantId, 'categories', scope, { enabled: Boolean(target) });
  const conflict = isPreconditionFailed(transfer.error);
  const serverErrors = fieldErrors(transfer.error);
  const errors = { ...serverErrors, ...clientErrors };
  const labels = {
    newOwnerUnitId: t('risk.transfer.newOwner'),
    newOwnerUnitType: t('risk.transfer.newOwner'),
    objectiveId: t('risk.transfer.objective'),
    categoryId: t('risk.transfer.category'),
    reason: t('risk.transfer.reason'),
  };

  function set(field: keyof typeof values, value: string) {
    setValues((v) => ({ ...v, [field]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const issues: Record<string, string> = {};
    for (const field of ['newOwnerUnitId', 'objectiveId', 'categoryId'] as const) {
      if (!values[field]) issues[field] = t('form.validation.required');
    }
    setClientErrors(issues);
    setSubmitCount((n) => n + 1);
    if (Object.keys(issues).length > 0 || !target) return;
    try {
      await transfer.mutateAsync({
        risk,
        idempotencyKey: key,
        body: {
          newOwnerUnitType: target.unitType,
          newOwnerUnitId: target.id,
          objectiveId: values.objectiveId,
          categoryId: values.categoryId,
          ...(values.reason.trim() ? { reason: values.reason.trim() } : {}),
        },
      });
      renew();
      notify(t('risk.transfer.done', { code: risk.riskCode, unit: target.name }));
      onDone(target);
    } catch {
      setSubmitCount((n) => n + 1);
    }
  }

  const options = (items: { id: string; name: string; isActive: boolean }[] | undefined) =>
    (items ?? []).filter((i) => i.isActive);
  const message =
    transfer.error && !conflict && Object.keys(serverErrors).length === 0 ? mutationMessage(transfer.error, t) : null;

  return (
    <Modal title={t('risk.transfer.title')} description={t('risk.transfer.help')} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        {conflict ? <ConflictNotice onReload={onClose} /> : null}
        <FormErrorSummary errors={errors} labels={labels} idPrefix="transfer" submitCount={submitCount} message={message} />
        {!risk.isDraft ? (
          <div className="notice" role="note">
            <p>{t('risk.transfer.activeNeedsAssessment')}</p>
          </div>
        ) : null}
        <Field id="transfer-newOwnerUnitId" label={labels.newOwnerUnitId} required error={errors.newOwnerUnitId}>
          <select
            id="transfer-newOwnerUnitId"
            className="select"
            value={values.newOwnerUnitId}
            onChange={(e) => set('newOwnerUnitId', e.target.value)}
            {...describedBy('transfer-newOwnerUnitId', { error: errors.newOwnerUnitId })}
          >
            <option value="">{t('risk.notSelected')}</option>
            {units.map((u) => (
              <option key={u.id} value={u.id}>
                {unitLabel(u)}
              </option>
            ))}
          </select>
        </Field>
        <Field
          id="transfer-objectiveId"
          label={labels.objectiveId}
          required
          help={t('risk.transfer.catalogHelp')}
          error={errors.objectiveId}
        >
          <select
            id="transfer-objectiveId"
            className="select"
            value={values.objectiveId}
            disabled={!target}
            onChange={(e) => set('objectiveId', e.target.value)}
            {...describedBy('transfer-objectiveId', { help: true, error: errors.objectiveId })}
          >
            <option value="">{t('risk.notSelected')}</option>
            {options(objectives.data).map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id="transfer-categoryId" label={labels.categoryId} required error={errors.categoryId}>
          <select
            id="transfer-categoryId"
            className="select"
            value={values.categoryId}
            disabled={!target}
            onChange={(e) => set('categoryId', e.target.value)}
            {...describedBy('transfer-categoryId', { error: errors.categoryId })}
          >
            <option value="">{t('risk.notSelected')}</option>
            {options(categories.data).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id="transfer-reason" label={labels.reason} error={errors.reason}>
          <textarea
            id="transfer-reason"
            className="textarea"
            value={values.reason}
            onChange={(e) => set('reason', e.target.value)}
            {...describedBy('transfer-reason', { error: errors.reason })}
          />
        </Field>
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={transfer.isPending}>
            {t('risk.transfer.submit')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
