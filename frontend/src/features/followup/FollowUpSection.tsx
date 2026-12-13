import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Badge } from '../../components/Badge';
import { EmptyState } from '../../components/EmptyState';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { describedBy, mutationMessage } from '../../components/formHelpers';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import type { RiskDetail } from '../risks/api';
import { useFormatDate } from '../risks/helpers';
import { FOLLOW_UP_TYPES, useCreateFollowUp, useFollowUps, type FollowUpType } from './api';

/**
 * UX-011: opfølgningslog i omvendt kronologi. Bruger og tidspunkt registreres af serveren; en
 * logpost ændrer ikke status eller vurdering (FOL-010). Kun ejerenheden skriver (F7-06).
 */
export function FollowUpSection({ risk, writable }: { risk: RiskDetail; writable: boolean }) {
  const { t } = useTranslation();
  return (
    <section className="panel" aria-labelledby="followup-title">
      <div className="panel__header">
        <h2 id="followup-title" className="panel__title">
          {t('followUp.title')}
        </h2>
      </div>
      <p className="panel__help">{t('followUp.help')}</p>
      {writable ? <FollowUpForm risk={risk} /> : <p className="panel__help">{t('followUp.readOnly')}</p>}
      <FollowUpLog risk={risk} />
    </section>
  );
}

/** Logvisning; genbruges read-only i Historik (UX-013, F7-15). */
export function FollowUpLog({ risk }: { risk: RiskDetail }) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const entries = useFollowUps(activeTenant?.id ?? '', risk.id);
  if (entries.isPending || entries.error) return <QueryState query={entries} />;
  if (entries.data.length === 0) return <EmptyState title={t('followUp.empty')} body={t('followUp.emptyBody')} />;
  return (
    <ol className="timeline" aria-label={t('followUp.title')}>
      {entries.data.map((entry) => (
        <li key={entry.id} className="timeline__item">
          <div className="card__badges">
            <Badge>{t(`followUp.type.${entry.entryType}`)}</Badge>
            <span className="timeline__meta">
              {t('followUp.meta', { user: entry.createdBy.displayName, date: formatDate(entry.createdAt, true) })}
            </span>
          </div>
          <p className="timeline__text">{entry.text}</p>
        </li>
      ))}
    </ol>
  );
}

function FollowUpForm({ risk }: { risk: RiskDetail }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const create = useCreateFollowUp(activeTenant?.id ?? '', risk.id);
  const { key, renew } = useIdempotencyKey();
  const [entryType, setEntryType] = useState<FollowUpType>('OBSERVATION');
  const [text, setText] = useState('');
  const [error, setError] = useState<string | undefined>();
  const serverErrors = fieldErrors(create.error);
  const textError = error ?? serverErrors.text;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) {
      setError(t('form.validation.required'));
      return;
    }
    setError(undefined);
    try {
      await create.mutateAsync({ entryType, text: text.trim(), idempotencyKey: key });
      renew();
      setText('');
      notify(t('followUp.created'));
    } catch {
      // Vises nedenfor.
    }
  }

  return (
    <form className="form" onSubmit={submit} noValidate aria-labelledby="followup-new-title">
      <h3 id="followup-new-title" className="card__title">
        {t('followUp.newTitle')}
      </h3>
      <Field id="followup-type" label={t('followUp.field.type')} required>
        <select
          id="followup-type"
          className="select"
          value={entryType}
          onChange={(e) => setEntryType(e.target.value as FollowUpType)}
        >
          {FOLLOW_UP_TYPES.map((type) => (
            <option key={type} value={type}>
              {t(`followUp.type.${type}`)}
            </option>
          ))}
        </select>
      </Field>
      <Field id="followup-text" label={t('followUp.field.text')} required error={textError}>
        <textarea
          id="followup-text"
          className="textarea"
          value={text}
          onChange={(e) => setText(e.target.value)}
          {...describedBy('followup-text', { error: textError })}
        />
      </Field>
      {create.error && Object.keys(serverErrors).length === 0 ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(create.error, t)}</p>
        </div>
      ) : null}
      <div className="form-actions">
        <button type="submit" className="button button--primary" disabled={create.isPending}>
          {t('followUp.submit')}
        </button>
      </div>
    </form>
  );
}
