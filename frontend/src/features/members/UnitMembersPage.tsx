import { useMemo, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useOutletContext } from 'react-router';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Badge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { PageHeader } from '../../components/PageHeader';
import { PersonPicker } from '../../components/PersonPicker';
import { QueryState } from '../../components/QueryState';
import { describedBy, hasQueryState, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import type { UnitOutletContext } from '../units/UnitLayout';
import {
  UNIT_ROLES,
  useCreateUnitMember,
  useTenantMembers,
  useUnitMembers,
  useUpdateUnitMember,
  type UnitMember,
  type UnitRole,
} from './api';
import { useAdminCapabilities } from './permissions';
import { RoleDialog } from './RoleDialog';

type Action = { kind: 'role' | 'toggle'; member: UnitMember } | null;

/**
 * UX-018 enhedsniveau: virksomhedsadministrator eller enhedsadministrator administrerer
 * medlemskab og rolle i enheden – tilføj eksisterende tenantbruger, tildel/ændr rolle og fjern
 * adgang med bekræftelse. Ingen selvtilmelding (IAM-004).
 */
export function UnitMembersPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { notify } = useFeedback();
  const { unit } = useOutletContext<UnitOutletContext>();
  const tenantId = activeTenant?.id ?? '';
  const { mayAdministerUnitMembers } = useAdminCapabilities();
  const members = useUnitMembers(tenantId, unit.unitType, unit.id);
  const update = useUpdateUnitMember(tenantId, unit.unitType, unit.id);
  const [action, setAction] = useState<Action>(null);

  function close() {
    update.reset();
    setAction(null);
  }

  async function save(member: UnitMember, body: { role?: UnitRole; isActive?: boolean }) {
    try {
      await update.mutateAsync({ member, body });
      notify(t('common.saved'));
      close();
    } catch {
      // Fejlen vises i dialogen.
    }
  }

  return (
    <>
      <PageHeader
        title={t('members.unit.title')}
        help={t('members.unit.help', { unit: unit.name })}
        breadcrumb={[activeTenant?.name, unit.name]}
      />
      {mayAdministerUnitMembers ? (
        <AddUnitMemberPanel tenantId={tenantId} existing={members.data ?? []} />
      ) : null}
      {hasQueryState(members) ? (
        <QueryState query={members} />
      ) : (
        <section className="panel" aria-labelledby="unit-members-title">
          <div className="panel__header">
            <h2 id="unit-members-title" className="panel__title">
              {t('members.unit.listTitle', { count: members.data?.length ?? 0 })}
            </h2>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t('members.field.name')}</th>
                  <th scope="col">{t('members.field.role')}</th>
                  <th scope="col">{t('members.field.access')}</th>
                  {mayAdministerUnitMembers ? (
                    <th scope="col">
                      <span className="visually-hidden">{t('common.actions')}</span>
                    </th>
                  ) : null}
                </tr>
              </thead>
              <tbody>
                {(members.data ?? []).map((member) => (
                  <tr key={member.id}>
                    <td>
                      <span className="table__primary">{member.user.displayName}</span>
                      {member.user.email ? <span className="table__secondary">{member.user.email}</span> : null}
                      {member.user.isActive ? null : (
                        <span className="table__secondary">{t('members.profileDeactivated')}</span>
                      )}
                    </td>
                    <td>{t(`unit.role.${member.role}`)}</td>
                    <td>
                      <Badge tone={member.isActive ? 'neutral' : 'muted'}>
                        {t(member.isActive ? 'members.hasAccess' : 'members.accessRemoved')}
                      </Badge>
                    </td>
                    {mayAdministerUnitMembers ? (
                      <td>
                        <div className="table__actions">
                          <button
                            type="button"
                            className="button button--small"
                            aria-label={t('members.changeRoleFor', { name: member.user.displayName })}
                            onClick={() => setAction({ kind: 'role', member })}
                          >
                            {t('members.changeRole')}
                          </button>
                          <button
                            type="button"
                            className={member.isActive ? 'button button--small button--danger' : 'button button--small'}
                            aria-label={t(member.isActive ? 'members.removeAccessFor' : 'members.restoreAccessFor', {
                              name: member.user.displayName,
                            })}
                            onClick={() => setAction({ kind: 'toggle', member })}
                          >
                            {t(member.isActive ? 'members.removeAccess' : 'members.restoreAccess')}
                          </button>
                        </div>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {action?.kind === 'role' ? (
        <RoleDialog
          title={t('members.changeRoleFor', { name: action.member.user.displayName })}
          roles={UNIT_ROLES}
          current={action.member.role}
          roleLabel={(role) => t(`unit.role.${role}`)}
          pending={update.isPending}
          error={update.error}
          conflictKey="members.conflict.unitUpdate"
          onSave={(role) => void save(action.member, { role })}
          onReload={() => {
            void members.refetch();
            close();
          }}
          onCancel={close}
        />
      ) : null}
      {action?.kind === 'toggle' ? (
        <ConfirmDialog
          title={t(action.member.isActive ? 'members.removeAccessTitle' : 'members.restoreAccessTitle')}
          description={t(action.member.isActive ? 'members.removeAccessBody' : 'members.restoreAccessBody', {
            name: action.member.user.displayName,
            unit: unit.name,
          })}
          confirmLabel={t(action.member.isActive ? 'members.removeAccess' : 'members.restoreAccess')}
          pending={update.isPending}
          error={
            update.error
              ? isPreconditionFailed(update.error)
                ? t('concurrency.message')
                : mutationMessage(update.error, t, 'members.conflict.unitUpdate')
              : null
          }
          onConfirm={() => void save(action.member, { isActive: !action.member.isActive })}
          onCancel={close}
        />
      ) : null}
    </>
  );
}

/** Tilføj eksisterende, aktiv tenantbruger til enheden (UX-018). */
function AddUnitMemberPanel({ tenantId, existing }: { tenantId: string; existing: UnitMember[] }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { unit } = useOutletContext<UnitOutletContext>();
  const tenantMembers = useTenantMembers(tenantId);
  const create = useCreateUnitMember(tenantId, unit.unitType, unit.id);
  const idempotency = useIdempotencyKey();
  const [userId, setUserId] = useState('');
  const [role, setRole] = useState<UnitRole>('USER');
  const [missing, setMissing] = useState(false);

  // Kun aktive tenantbrugere uden eksisterende medlemskab (inaktive genaktiveres i listen, F4-10).
  const candidates = useMemo(() => {
    const taken = new Set(existing.map((m) => m.id));
    return (tenantMembers.data ?? []).filter((m) => m.isActive && !taken.has(m.id)).map((m) => m.user);
  }, [tenantMembers.data, existing]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!userId) {
      setMissing(true);
      return;
    }
    setMissing(false);
    try {
      const created = await create.mutateAsync({ body: { userId, role }, idempotencyKey: idempotency.key });
      idempotency.renew();
      setUserId('');
      setRole('USER');
      notify(t('members.unit.added', { name: created.user.displayName, unit: unit.name }));
    } catch {
      // Fejlen vises nedenfor.
    }
  }

  const userError = missing ? t('form.validation.required') : fieldErrors(create.error).userId;
  return (
    <section className="panel" aria-labelledby="add-unit-member-title">
      <div className="panel__header">
        <h2 id="add-unit-member-title" className="panel__title">
          {t('members.unit.add')}
        </h2>
      </div>
      {tenantMembers.error ? (
        <QueryState query={tenantMembers} />
      ) : (
        <form className="form" noValidate onSubmit={(event) => void submit(event)}>
          {create.error ? (
            <div className="notice notice--error" role="alert">
              <p>{mutationMessage(create.error, t, 'members.conflict.unitCreate')}</p>
            </div>
          ) : null}
          <div className="form-grid">
            <Field id="unit-member-user" label={t('members.field.user')} required error={userError}>
              <PersonPicker
                id="unit-member-user"
                people={candidates}
                value={userId}
                onChange={(event) => setUserId(event.target.value)}
                {...describedBy('unit-member-user', { error: userError })}
              />
            </Field>
            <Field id="unit-member-role" label={t('members.field.role')} required>
              <select
                id="unit-member-role"
                className="select"
                value={role}
                onChange={(event) => setRole(event.target.value as UnitRole)}
              >
                {UNIT_ROLES.map((option) => (
                  <option key={option} value={option}>
                    {t(`unit.role.${option}`)}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <div className="form-actions">
            <button type="submit" className="button button--primary" disabled={create.isPending}>
              {t('members.unit.addSubmit')}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
