import { useId, useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useIdempotencyKey } from '../../api/forms';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { describedBy, mutationMessage } from '../../components/formHelpers';
import { Modal } from '../../components/Modal';
import { useSession } from '../../contexts/session';
import {
  ACTIVE_STATUSES,
  useRiskLifecycle,
  useSoftDeleteRisk,
  type ActiveStatus,
  type LifecycleCommand,
  type RiskDetail,
  type RiskSummary,
} from './api';

type RiskRef = Pick<RiskSummary, 'id' | 'version' | 'riskCode' | 'title' | 'status'>;

interface FrameProps {
  title: string;
  description: string;
  confirmLabel: string;
  pending: boolean;
  error: string | null;
  danger?: boolean;
  onSubmit(): void;
  onClose(): void;
  children?: ReactNode;
}

/** Kort beslutningsdialog (05 §6.4). Knappen deaktiveres under request (05 §6.3). */
function DialogFrame({ title, description, confirmLabel, pending, error, danger, onSubmit, onClose, children }: FrameProps) {
  const { t } = useTranslation();
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }
  return (
    <Modal title={title} description={description} onClose={onClose}>
      <form className="form" onSubmit={submit} noValidate>
        {error ? (
          <div className="notice notice--error" role="alert">
            <p>{error}</p>
          </div>
        ) : null}
        {children}
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className={danger ? 'button button--danger' : 'button button--primary'} disabled={pending}>
            {confirmLabel}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function useLifecycleRunner(risk: RiskRef, onDone: (result: RiskDetail) => void) {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const lifecycle = useRiskLifecycle(activeTenant?.id ?? '');
  const { key, renew } = useIdempotencyKey();
  async function run(command: LifecycleCommand) {
    try {
      const result = await lifecycle.mutateAsync({ risk, command, idempotencyKey: key });
      renew();
      onDone(result);
    } catch {
      // Fejlen vises i dialogen; samme nøgle genbruges ved retry af samme handling.
    }
  }
  const error = lifecycle.error ? mutationMessage(lifecycle.error, t, 'risk.error.transition') : null;
  return { run, pending: lifecycle.isPending, error };
}

/** Skift mellem Open, Mitigating og Accepted (05 §7.8 Statusændring, RSK-028). */
export function StatusDialog({ risk, onClose }: { risk: RiskRef; onClose(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const id = useId();
  const options = ACTIVE_STATUSES.filter((s) => s !== risk.status);
  const [status, setStatus] = useState<ActiveStatus>(options[0] ?? 'OPEN');
  const [reason, setReason] = useState('');
  const { run, pending, error } = useLifecycleRunner(risk, () => {
    notify(t('risk.feedback.statusChanged', { status: t(`risk.status.${status}`) }));
    onClose();
  });
  return (
    <DialogFrame
      title={t('risk.dialog.status.title', { code: risk.riskCode })}
      description={t('risk.dialog.status.body', { code: risk.riskCode, title: risk.title })}
      confirmLabel={t('risk.dialog.status.confirm')}
      pending={pending}
      error={error}
      onClose={onClose}
      onSubmit={() => void run({ kind: 'status', status, reason: reason.trim() || null })}
    >
      <fieldset className="fieldset">
        <legend className="field__label">{t('risk.field.status')}</legend>
        <div className="fieldset__options">
          {options.map((option) => (
            <label key={option} className="choice">
              <input
                type="radio"
                name={`${id}-status`}
                value={option}
                checked={status === option}
                onChange={() => setStatus(option)}
              />{' '}
              {t(`risk.status.${option}`)}
            </label>
          ))}
        </div>
      </fieldset>
      <Field id={`${id}-reason`} label={t('risk.dialog.reasonOptional')}>
        <textarea id={`${id}-reason`} className="textarea" value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </DialogFrame>
  );
}

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

/** Luk risiko: obligatorisk begrundelse og lukkedato (RSK-029/RSK-030, UX-A09). */
export function CloseDialog({ risk, onClose }: { risk: RiskRef; onClose(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const id = useId();
  const [reason, setReason] = useState('');
  const [closedOn, setClosedOn] = useState(today());
  const [touched, setTouched] = useState(false);
  const { run, pending, error } = useLifecycleRunner(risk, () => {
    notify(t('risk.feedback.closed'));
    onClose();
  });
  const reasonError = touched && !reason.trim() ? t('form.validation.required') : undefined;
  const dateError = touched && closedOn > today() ? t('risk.validation.closedOnFuture') : undefined;
  return (
    <DialogFrame
      title={t('risk.dialog.close.title', { code: risk.riskCode })}
      description={t('risk.dialog.close.body', { code: risk.riskCode, title: risk.title })}
      confirmLabel={t('risk.dialog.close.confirm')}
      pending={pending}
      error={error}
      onClose={onClose}
      onSubmit={() => {
        setTouched(true);
        if (!reason.trim() || closedOn > today()) return;
        void run({ kind: 'close', reason: reason.trim(), closedOn: closedOn || null });
      }}
    >
      <Field id={`${id}-reason`} label={t('risk.dialog.close.reason')} required error={reasonError}>
        <textarea
          id={`${id}-reason`}
          className="textarea"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          {...describedBy(`${id}-reason`, { error: reasonError })}
        />
      </Field>
      <Field id={`${id}-date`} label={t('risk.dialog.close.date')} required error={dateError}>
        <input
          id={`${id}-date`}
          className="input"
          type="date"
          max={today()}
          value={closedOn}
          onChange={(e) => setClosedOn(e.target.value)}
          {...describedBy(`${id}-date`, { error: dateError })}
        />
      </Field>
    </DialogFrame>
  );
}

/** Genåbn: status bliver altid Open (RSK-029, 05 Kontraktpræciseringer). */
export function ReopenDialog({ risk, onClose }: { risk: RiskRef; onClose(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { run, pending, error } = useLifecycleRunner(risk, () => {
    notify(t('risk.feedback.reopened'));
    onClose();
  });
  return (
    <DialogFrame
      title={t('risk.dialog.reopen.title', { code: risk.riskCode })}
      description={t('risk.dialog.reopen.body', { code: risk.riskCode, title: risk.title })}
      confirmLabel={t('risk.dialog.reopen.confirm')}
      pending={pending}
      error={error}
      onClose={onClose}
      onSubmit={() => void run({ kind: 'reopen' })}
    />
  );
}

/** Flyt til papirkurv (flow 8.6): destruktiv dialog med Risk ID og obligatorisk begrundelse. */
export function TrashDialog({ risk, onClose, onDone }: { risk: RiskRef; onClose(): void; onDone?(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const remove = useSoftDeleteRisk(activeTenant?.id ?? '');
  const id = useId();
  const [reason, setReason] = useState('');
  const [touched, setTouched] = useState(false);
  const reasonError = touched && !reason.trim() ? t('form.validation.required') : undefined;
  async function submit() {
    setTouched(true);
    if (!reason.trim()) return;
    try {
      await remove.mutateAsync({ risk, reason: reason.trim() });
      notify(t('risk.feedback.trashed'));
      onClose();
      onDone?.();
    } catch {
      // Vises i dialogen.
    }
  }
  return (
    <DialogFrame
      title={t('risk.dialog.trash.title', { code: risk.riskCode })}
      description={t('risk.dialog.trash.body', { code: risk.riskCode, title: risk.title })}
      confirmLabel={t('risk.dialog.trash.confirm')}
      pending={remove.isPending}
      error={remove.error ? mutationMessage(remove.error, t, 'risk.error.transition') : null}
      danger
      onClose={onClose}
      onSubmit={() => void submit()}
    >
      <Field id={`${id}-reason`} label={t('risk.dialog.trash.reason')} required error={reasonError}>
        <textarea
          id={`${id}-reason`}
          className="textarea"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          {...describedBy(`${id}-reason`, { error: reasonError })}
        />
      </Field>
    </DialogFrame>
  );
}

/** Gendan fra papirkurven (UX-016): alle relationer og historik bevares; status bevares. */
export function RestoreDialog({ risk, onClose, onDone }: { risk: RiskRef; onClose(): void; onDone(result: RiskDetail): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { run, pending, error } = useLifecycleRunner(risk, (result) => {
    notify(t('risk.feedback.restored'));
    onClose();
    onDone(result);
  });
  return (
    <DialogFrame
      title={t('risk.dialog.restore.title', { code: risk.riskCode })}
      description={t('risk.dialog.restore.body', {
        code: risk.riskCode,
        title: risk.title,
        status: t(`risk.status.${risk.status}`),
      })}
      confirmLabel={t('risk.dialog.restore.confirm')}
      pending={pending}
      error={error}
      onClose={onClose}
      onSubmit={() => void run({ kind: 'restore' })}
    />
  );
}
