import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Badge } from '../../components/Badge';
import { EmptyState } from '../../components/EmptyState';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { describedBy, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { Modal } from '../../components/Modal';
import { ConflictNotice } from '../../components/MutationError';
import { PersonPicker } from '../../components/PersonPicker';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { useUnitMembers } from '../members/api';
import type { RiskDetail, UnitRef } from '../risks/api';
import { useFormatDate } from '../risks/helpers';
import {
  ACTION_STATUSES,
  isActionOverdue,
  todayIso,
  useActions,
  useCreateAction,
  useUpdateAction,
  type ActionStatus,
  type MitigatingAction,
  type MitigatingActionUpdate,
} from './api';

interface ActionsSectionProps {
  risk: RiskDetail;
  /** Enheden i URL'en (F7-16): ejer → fælles og lokale handlinger; tilknyttet → kun lokale. */
  contextUnit: UnitRef;
}

/**
 * UX-010: mitigerende handlinger. Fælles handlinger vedligeholdes af ejerenheden; lokale af den
 * lokale enhed (ACT-003/ACT-004). Overskredne deadlines markeres kun for åbne handlinger.
 */
export function ActionsSection({ risk, contextUnit }: ActionsSectionProps) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const actions = useActions(tenantId, risk.id);
  const [editing, setEditing] = useState<MitigatingAction | 'new' | null>(null);
  const owned = contextUnit.id === risk.ownerUnit.id;
  const linked = !owned && risk.linkedUnits.some((l) => l.unit.id === contextUnit.id);
  const writable = (owned || linked) && !risk.isDeleted;
  const today = todayIso();

  function canEdit(action: MitigatingAction): boolean {
    if (!writable) return false;
    return action.scope === 'COMMON' ? owned : action.localUnitId === contextUnit.id;
  }

  function unitName(unitId: string | null | undefined): string {
    if (unitId === risk.ownerUnit.id) return risk.ownerUnit.name;
    return risk.linkedUnits.find((l) => l.unit.id === unitId)?.unit.name ?? '–';
  }

  const items = actions.data ?? [];

  return (
    <section className="panel" aria-labelledby="actions-title">
      <div className="panel__header">
        <h2 id="actions-title" className="panel__title">
          {t('action.title')}
        </h2>
        {writable ? (
          <button type="button" className="button button--primary" onClick={() => setEditing('new')}>
            {t('action.new')}
          </button>
        ) : null}
      </div>
      {linked ? <p className="panel__help">{t('action.linkedOnlyLocal', { unit: contextUnit.name })}</p> : null}
      {actions.isPending || actions.error ? (
        <QueryState query={actions} />
      ) : items.length === 0 ? (
        <EmptyState title={t('action.empty')} body={t('action.emptyBody')} />
      ) : (
        <ul className="card-list action-cards">
          {items.map((action) => {
            const overdue = isActionOverdue(action, today);
            return (
              <li key={action.id} className={overdue ? 'card action-card action-card--overdue' : 'card action-card'}>
                <div className="action-card__header">
                  <h3 className="card__title">{action.description}</h3>
                  {canEdit(action) ? (
                    <button
                      type="button"
                      className="button button--small"
                      aria-label={`${t('action.edit')}: ${action.description}`}
                      onClick={() => setEditing(action)}
                    >
                      {t('action.edit')}
                    </button>
                  ) : null}
                </div>
                <div className="card__badges">
                  <Badge tone={action.status === 'COMPLETED' || action.status === 'CANCELLED' ? 'muted' : 'strong'}>
                    {t(`action.status.${action.status}`)}
                  </Badge>
                  <Badge>
                    {action.scope === 'COMMON'
                      ? t('action.scope.COMMON')
                      : t('action.scopeLocalFor', { unit: unitName(action.localUnitId) })}
                  </Badge>
                  {overdue ? <span className="overdue-marker">{t('action.overdue')}</span> : null}
                </div>
                <dl className="detail-list detail-list--compact">
                  <div className="detail-list__row">
                    <dt>{t('action.field.responsible')}</dt>
                    <dd>{action.responsibleUser.displayName}</dd>
                  </div>
                  <div className="detail-list__row">
                    <dt>{t('action.field.deadline')}</dt>
                    <dd>{formatDate(action.deadline)}</dd>
                  </div>
                  <div className="detail-list__row">
                    <dt>{t('action.field.expectedEffect')}</dt>
                    <dd>{action.expectedEffect}</dd>
                  </div>
                  {action.scope === 'COMMON' && (action.relevantUnitIds ?? []).length > 0 ? (
                    <div className="detail-list__row">
                      <dt>{t('action.field.relevantUnits')}</dt>
                      <dd>{(action.relevantUnitIds ?? []).map(unitName).join(', ')}</dd>
                    </div>
                  ) : null}
                  <div className="detail-list__row">
                    <dt>{t('action.field.updatedAt')}</dt>
                    <dd>{formatDate(action.updatedAt, true)}</dd>
                  </div>
                </dl>
              </li>
            );
          })}
        </ul>
      )}
      {editing ? (
        <ActionDialog
          risk={risk}
          contextUnit={contextUnit}
          owned={owned}
          action={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
        />
      ) : null}
    </section>
  );
}

interface FormValues {
  description: string;
  responsibleUserId: string;
  deadline: string;
  status: ActionStatus;
  expectedEffect: string;
  scope: 'COMMON' | 'LOCAL';
  relevantUnitIds: string[];
}

const TEXT_FIELDS = ['description', 'responsibleUserId', 'deadline', 'expectedEffect'] as const;

interface ActionDialogProps {
  risk: RiskDetail;
  contextUnit: UnitRef;
  owned: boolean;
  action: MitigatingAction | null;
  onClose(): void;
}

function ActionDialog({ risk, contextUnit, owned, action, onClose }: ActionDialogProps) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const create = useCreateAction(tenantId, risk.id);
  const update = useUpdateAction(tenantId, risk.id);
  const { key, renew } = useIdempotencyKey();
  const initial: FormValues = action
    ? {
        description: action.description,
        responsibleUserId: action.responsibleUser.id,
        deadline: action.deadline,
        status: action.status,
        expectedEffect: action.expectedEffect,
        scope: action.scope,
        relevantUnitIds: action.relevantUnitIds ?? [],
      }
    : {
        description: '',
        responsibleUserId: '',
        deadline: '',
        status: 'NOT_STARTED',
        expectedEffect: '',
        scope: owned ? 'COMMON' : 'LOCAL',
        relevantUnitIds: [],
      };
  const [values, setValues] = useState<FormValues>(initial);
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});
  const [submitCount, setSubmitCount] = useState(0);
  // Ansvarlig: medlemmer af den enhed, der vedligeholder handlingen (F7-05). Fælles handlinger
  // vælges blandt ejerenhedens medlemmer; serveren accepterer også tilknyttede enheders.
  const memberUnit = values.scope === 'COMMON' ? risk.ownerUnit : contextUnit;
  const members = useUnitMembers(tenantId, memberUnit.unitType, memberUnit.id);
  const people = (members.data ?? [])
    .filter((m) => (m.isActive && m.user.isActive) || m.user.id === values.responsibleUserId)
    .map((m) => m.user);
  const mutation = action ? update : create;
  const conflict = isPreconditionFailed(update.error);
  const serverErrors = fieldErrors(mutation.error);
  const errors = { ...serverErrors, ...clientErrors };
  const riskUnits = [risk.ownerUnit, ...risk.linkedUnits.map((l) => l.unit)];

  const labels: Record<string, string> = {
    description: t('action.field.description'),
    responsibleUserId: t('action.field.responsible'),
    deadline: t('action.field.deadline'),
    status: t('action.field.status'),
    expectedEffect: t('action.field.expectedEffect'),
    scope: t('action.field.scope'),
    localUnitId: t('action.field.scope'),
    relevantUnitIds: t('action.field.relevantUnits'),
  };

  function set<K extends keyof FormValues>(field: K, value: FormValues[K]) {
    setValues((v) => ({ ...v, [field]: value }));
  }

  function changes(): MitigatingActionUpdate {
    const body: MitigatingActionUpdate = {};
    if (values.description !== initial.description) body.description = values.description.trim();
    if (values.responsibleUserId !== initial.responsibleUserId) body.responsibleUserId = values.responsibleUserId;
    if (values.deadline !== initial.deadline) body.deadline = values.deadline;
    if (values.status !== initial.status) body.status = values.status;
    if (values.expectedEffect !== initial.expectedEffect) body.expectedEffect = values.expectedEffect.trim();
    if (values.scope === 'COMMON' && values.relevantUnitIds.join() !== initial.relevantUnitIds.join()) {
      body.relevantUnitIds = values.relevantUnitIds;
    }
    return body;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const issues: Record<string, string> = {};
    for (const field of TEXT_FIELDS) {
      if (!values[field].trim()) issues[field] = t('form.validation.required');
    }
    setClientErrors(issues);
    setSubmitCount((n) => n + 1);
    if (Object.keys(issues).length > 0) return;
    try {
      if (action) {
        const body = changes();
        if (Object.keys(body).length > 0) await update.mutateAsync({ action, body });
        notify(t('action.updated'));
      } else {
        await create.mutateAsync({
          idempotencyKey: key,
          body: {
            description: values.description.trim(),
            responsibleUserId: values.responsibleUserId,
            deadline: values.deadline,
            status: values.status,
            expectedEffect: values.expectedEffect.trim(),
            scope: values.scope,
            ...(values.scope === 'LOCAL'
              ? { localUnitType: contextUnit.unitType, localUnitId: contextUnit.id }
              : { relevantUnitIds: values.relevantUnitIds }),
          },
        });
        renew();
        notify(t('action.created'));
      }
      onClose();
    } catch {
      setSubmitCount((n) => n + 1);
    }
  }

  const message =
    mutation.error && !conflict && Object.keys(serverErrors).length === 0 ? mutationMessage(mutation.error, t) : null;

  return (
    <Modal title={action ? t('action.dialogEdit') : t('action.dialogNew')} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        {conflict ? <ConflictNotice onReload={onClose} /> : null}
        <FormErrorSummary errors={errors} labels={labels} idPrefix="action" submitCount={submitCount} message={message} />
        <Field id="action-description" label={labels.description ?? ''} required error={errors.description}>
          <textarea
            id="action-description"
            className="textarea"
            value={values.description}
            onChange={(e) => set('description', e.target.value)}
            {...describedBy('action-description', { error: errors.description })}
          />
        </Field>
        {!action ? (
          <Field
            id="action-scope"
            label={labels.scope ?? ''}
            required
            help={owned ? t('action.scopeHelp') : t('action.linkedOnlyLocal', { unit: contextUnit.name })}
          >
            <select
              id="action-scope"
              className="select"
              value={values.scope}
              disabled={!owned}
              onChange={(e) => set('scope', e.target.value === 'LOCAL' ? 'LOCAL' : 'COMMON')}
              {...describedBy('action-scope', { help: true })}
            >
              {owned ? <option value="COMMON">{t('action.scope.COMMON')}</option> : null}
              <option value="LOCAL">{t('action.scopeLocalFor', { unit: contextUnit.name })}</option>
            </select>
          </Field>
        ) : null}
        <div className="form-grid">
          <Field id="action-responsibleUserId" label={labels.responsibleUserId ?? ''} required error={errors.responsibleUserId}>
            <PersonPicker
              id="action-responsibleUserId"
              people={people}
              value={values.responsibleUserId}
              onChange={(e) => set('responsibleUserId', e.target.value)}
              {...describedBy('action-responsibleUserId', { error: errors.responsibleUserId })}
            />
          </Field>
          <Field id="action-deadline" label={labels.deadline ?? ''} required error={errors.deadline}>
            <input
              id="action-deadline"
              className="input"
              type="date"
              value={values.deadline}
              onChange={(e) => set('deadline', e.target.value)}
              {...describedBy('action-deadline', { error: errors.deadline })}
            />
          </Field>
          <Field id="action-status" label={labels.status ?? ''} required error={errors.status}>
            <select
              id="action-status"
              className="select"
              value={values.status}
              onChange={(e) => set('status', e.target.value as ActionStatus)}
            >
              {ACTION_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {t(`action.status.${status}`)}
                </option>
              ))}
            </select>
          </Field>
        </div>
        {values.status === 'COMPLETED' ? (
          // ACT-006: en afsluttet handling ændrer aldrig vurderingen automatisk.
          <div className="notice" role="note">
            <p>{t('action.completedInfo')}</p>
          </div>
        ) : null}
        <Field id="action-expectedEffect" label={labels.expectedEffect ?? ''} required error={errors.expectedEffect}>
          <textarea
            id="action-expectedEffect"
            className="textarea"
            value={values.expectedEffect}
            onChange={(e) => set('expectedEffect', e.target.value)}
            {...describedBy('action-expectedEffect', { error: errors.expectedEffect })}
          />
        </Field>
        {values.scope === 'COMMON' && owned && riskUnits.length > 1 ? (
          <fieldset className="fieldset">
            <legend className="field__label">{labels.relevantUnits}</legend>
            <ul className="choice-list">
              {riskUnits.map((unit) => (
                <li key={unit.id}>
                  <label className="choice">
                    <input
                      type="checkbox"
                      checked={values.relevantUnitIds.includes(unit.id)}
                      onChange={(e) =>
                        set(
                          'relevantUnitIds',
                          e.target.checked
                            ? [...values.relevantUnitIds, unit.id]
                            : values.relevantUnitIds.filter((id) => id !== unit.id),
                        )
                      }
                    />{' '}
                    {unit.code} · {unit.name}
                  </label>
                </li>
              ))}
            </ul>
            {errors.relevantUnitIds ? <span className="field__error">{errors.relevantUnitIds}</span> : null}
          </fieldset>
        ) : null}
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={mutation.isPending}>
            {t('common.save')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
