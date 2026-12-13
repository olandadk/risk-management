import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useOutletContext } from 'react-router';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { describedBy, mutationMessage } from '../../components/formHelpers';
import { PageHeader } from '../../components/PageHeader';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { useSession } from '../../contexts/session';
import type { UnitOutletContext } from '../units/UnitLayout';
import { useCreateRiskDraft } from './api';

/**
 * `/u/:unitId/risks/new` (UX-007, RSK-001–RSK-004). Den valgte enhed er låst som ansvarlig
 * enhed; Risk ID genereres af serveren og vises efter succes (aldrig i browseren).
 */
export function CreateRiskPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const create = useCreateRiskDraft(activeTenant?.id ?? '', { unitType: unit.unitType, unitId: unit.id });
  const { key } = useIdempotencyKey();
  const [title, setTitle] = useState('');
  const [riskEvent, setRiskEvent] = useState('');
  const [submitCount, setSubmitCount] = useState(0);
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});

  const serverErrors = fieldErrors(create.error);
  const errors = { ...serverErrors, ...clientErrors };
  const labels = { title: t('risk.field.title'), riskEvent: t('risk.field.riskEventDraft') };

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next: Record<string, string> = {};
    if (!title.trim()) next.title = t('form.validation.required');
    else if (title.trim().length > 300) next.title = t('form.validation.tooLong');
    if (!riskEvent.trim()) next.riskEvent = t('form.validation.required');
    setClientErrors(next);
    setSubmitCount((n) => n + 1);
    if (Object.keys(next).length > 0) return;
    try {
      const risk = await create.mutateAsync({ body: { title: title.trim(), riskEvent: riskEvent.trim() }, idempotencyKey: key });
      notify(t('risk.feedback.created', { code: risk.riskCode }));
      navigate(`/u/${unit.id}/risks/${risk.id}`, { state: { createdCode: risk.riskCode } });
    } catch {
      setSubmitCount((n) => n + 1);
    }
  }

  const message =
    create.error && Object.keys(serverErrors).length === 0 ? mutationMessage(create.error, t) : null;

  return (
    <>
      <PageHeader title={t('risk.create.title')} help={t('risk.create.help')} breadcrumb={[activeTenant?.name, unit.name]} />
      <form className="form panel" onSubmit={submit} noValidate>
        <UnsavedChangesGuard
          when={Boolean(title.trim() || riskEvent.trim()) && !create.isPending && !create.isSuccess}
        />
        <FormErrorSummary errors={errors} labels={labels} idPrefix="risk" submitCount={submitCount} message={message} />
        <Field id="risk-title" label={labels.title} required error={errors.title}>
          <input
            id="risk-title"
            className="input"
            value={title}
            maxLength={300}
            onChange={(e) => setTitle(e.target.value)}
            {...describedBy('risk-title', { error: errors.title })}
          />
        </Field>
        <Field id="risk-riskEvent" label={labels.riskEvent} required help={t('risk.help.riskEvent')} error={errors.riskEvent}>
          <textarea
            id="risk-riskEvent"
            className="textarea"
            value={riskEvent}
            onChange={(e) => setRiskEvent(e.target.value)}
            {...describedBy('risk-riskEvent', { help: true, error: errors.riskEvent })}
          />
        </Field>
        <Field id="risk-unit" label={t('risk.field.ownerUnit')} required help={t('risk.create.unitLocked')}>
          <input
            id="risk-unit"
            className="input"
            value={`${unit.code} – ${unit.name}`}
            readOnly
            aria-readonly="true"
            {...describedBy('risk-unit', { help: true })}
          />
        </Field>
        <div className="form-actions">
          <Link className="button" to={`/u/${unit.id}/risks`}>
            {t('common.cancel')}
          </Link>
          <button type="submit" className="button button--primary" disabled={create.isPending}>
            {t('risk.create.submit')}
          </button>
        </div>
      </form>
    </>
  );
}
