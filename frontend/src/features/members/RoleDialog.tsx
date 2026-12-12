import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Field } from '../../components/Field';
import { isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { Modal } from '../../components/Modal';
import { ConflictNotice } from '../../components/MutationError';

interface RoleDialogProps<R extends string> {
  title: string;
  roles: readonly R[];
  current: R;
  roleLabel(role: R): string;
  pending: boolean;
  error: unknown;
  conflictKey?: string;
  onSave(role: R): void;
  onReload(): void;
  onCancel(): void;
}

/** Tildel/ændr rolle (UX-018). Kun kontraktens roller kan vælges – ingen Viewer (06 §3.4). */
export function RoleDialog<R extends string>({
  title,
  roles,
  current,
  roleLabel,
  pending,
  error,
  conflictKey,
  onSave,
  onReload,
  onCancel,
}: RoleDialogProps<R>) {
  const { t } = useTranslation();
  const [role, setRole] = useState<R>(current);
  const stale = isPreconditionFailed(error);
  return (
    <Modal title={title} onClose={onCancel}>
      <form
        className="form"
        onSubmit={(event) => {
          event.preventDefault();
          if (role === current) onCancel();
          else onSave(role);
        }}
      >
        {stale ? <ConflictNotice onReload={onReload} /> : null}
        {error && !stale ? (
          <div className="notice notice--error" role="alert">
            <p>{mutationMessage(error, t, conflictKey)}</p>
          </div>
        ) : null}
        <Field id="role-dialog-role" label={t('members.field.role')} required>
          <select
            id="role-dialog-role"
            className="select"
            value={role}
            onChange={(event) => setRole(event.target.value as R)}
          >
            {roles.map((option) => (
              <option key={option} value={option}>
                {roleLabel(option)}
              </option>
            ))}
          </select>
        </Field>
        <div className="form-actions">
          <button type="button" className="button" onClick={onCancel}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={pending || stale}>
            {t('common.save')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
