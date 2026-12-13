import { zodResolver } from '@hookform/resolvers/zod';
import { useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Badge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Field } from '../../components/Field';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { Modal } from '../../components/Modal';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { useFeedback } from '../../components/feedback';
import { describedBy, hasQueryState, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { useSession } from '../../contexts/session';
import {
  TENANT_ROLES,
  useAnonymizeTenantUser,
  useCreateTenantMember,
  useTenantMembers,
  useUpdateTenantMember,
  type TenantMember,
  type TenantRole,
} from './api';
import { RoleDialog } from './RoleDialog';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const createSchema = z.object({
  entraObjectId: z.string().trim().regex(UUID, 'uuid'),
  displayName: z.string().trim().min(1, 'required'),
  email: z.union([z.literal(''), z.email('email')]),
  role: z.enum(['TENANT_ADMIN', 'MEMBER']),
});
type CreateValues = z.infer<typeof createSchema>;

type Action = { kind: 'role' | 'toggle' | 'anonymize'; member: TenantMember } | null;

const anonymizeSchema = z.object({ reason: z.string().trim().min(1, 'required') });
type AnonymizeValues = z.infer<typeof anonymizeSchema>;

/**
 * UX-018 tenantniveau (virksomhedsadministrator): tenantprofil og tenantrolle; søg efter bruger,
 * tilføj bruger med Entra objekt-ID (createTenantMember), skift rolle og deaktivér/genaktivér
 * profil med bekræftelse. Selvtilmelding vises ikke.
 * Fase 12 (F4-06): irreversibel anonymisering (anonymizeTenantUser) med obligatorisk begrundelse
 * og advarsel (05 »Admin user page: privileged anonymization action with irreversible-action
 * warning«). Backend leverer den anonyme label, som derefter vises historisk (05 §15).
 */
export function TenantMembersPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const { notify } = useFeedback();
  const tenantId = activeTenant?.id ?? '';
  const members = useTenantMembers(tenantId);
  const update = useUpdateTenantMember(tenantId);
  const [search, setSearch] = useState('');
  const [adding, setAdding] = useState(false);
  const [action, setAction] = useState<Action>(null);

  const visible = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    return (members.data ?? []).filter(
      (m) =>
        !needle ||
        m.user.displayName.toLocaleLowerCase().includes(needle) ||
        (m.user.email ?? '').toLocaleLowerCase().includes(needle),
    );
  }, [members.data, search]);

  function close() {
    update.reset();
    setAction(null);
  }

  async function save(member: TenantMember, body: { role?: TenantRole; isActive?: boolean }) {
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
        title={t('members.tenant.title')}
        help={t('members.tenant.help')}
        breadcrumb={[activeTenant?.name]}
        actions={
          <button type="button" className="button button--primary" onClick={() => setAdding(true)}>
            {t('members.tenant.add')}
          </button>
        }
      />
      {hasQueryState(members) ? (
        <QueryState query={members} />
      ) : (
        <section className="panel" aria-labelledby="tenant-members-title">
          <div className="panel__header">
            <h2 id="tenant-members-title" className="panel__title">
              {t('members.tenant.listTitle', { count: members.data?.length ?? 0 })}
            </h2>
          </div>
          <div className="toolbar" role="search">
            <div className="field">
              <label className="field__label" htmlFor="member-search">
                {t('members.search')}
              </label>
              <input
                id="member-search"
                className="input"
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            {search ? (
              <button type="button" className="button" onClick={() => setSearch('')}>
                {t('unit.select.noResults.clear')}
              </button>
            ) : null}
          </div>
          {visible.length === 0 ? (
            <p>{t('members.noResults')}</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">{t('members.field.name')}</th>
                    <th scope="col">{t('members.field.role')}</th>
                    <th scope="col">{t('common.status')}</th>
                    <th scope="col">
                      <span className="visually-hidden">{t('common.actions')}</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((member) => (
                    <tr key={member.id}>
                      <td>
                        <span className="table__primary">{member.user.displayName}</span>
                        {member.user.email ? <span className="table__secondary">{member.user.email}</span> : null}
                      </td>
                      <td>{t(`tenant.role.${member.role}`)}</td>
                      <td>
                        <Badge tone={member.isActive ? 'neutral' : 'muted'}>
                          {t(member.isActive ? 'common.active' : 'members.deactivated')}
                        </Badge>
                      </td>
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
                            aria-label={t(member.isActive ? 'members.deactivateFor' : 'members.reactivateFor', {
                              name: member.user.displayName,
                            })}
                            onClick={() => setAction({ kind: 'toggle', member })}
                          >
                            {t(member.isActive ? 'members.deactivate' : 'members.reactivate')}
                          </button>
                          <button
                            type="button"
                            className="button button--small button--danger"
                            aria-label={t('members.anonymizeFor', { name: member.user.displayName })}
                            onClick={() => setAction({ kind: 'anonymize', member })}
                          >
                            {t('members.anonymize')}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
      {adding ? <AddTenantMemberDialog tenantId={tenantId} onClose={() => setAdding(false)} /> : null}
      {action?.kind === 'role' ? (
        <RoleDialog
          title={t('members.changeRoleFor', { name: action.member.user.displayName })}
          roles={TENANT_ROLES}
          current={action.member.role}
          roleLabel={(role) => t(`tenant.role.${role}`)}
          pending={update.isPending}
          error={update.error}
          conflictKey="members.conflict.tenantUpdate"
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
          title={t(action.member.isActive ? 'members.deactivateTitle' : 'members.reactivateTitle')}
          description={t(action.member.isActive ? 'members.deactivateBody' : 'members.reactivateBody', {
            name: action.member.user.displayName,
            tenant: activeTenant?.name,
          })}
          confirmLabel={t(action.member.isActive ? 'members.deactivate' : 'members.reactivate')}
          pending={update.isPending}
          error={
            update.error
              ? isPreconditionFailed(update.error)
                ? t('concurrency.message')
                : mutationMessage(update.error, t, 'members.conflict.tenantUpdate')
              : null
          }
          onConfirm={() => void save(action.member, { isActive: !action.member.isActive })}
          onCancel={close}
        />
      ) : null}
      {action?.kind === 'anonymize' ? (
        <AnonymizeDialog tenantId={tenantId} member={action.member} onClose={() => setAction(null)} />
      ) : null}
    </>
  );
}

function AddTenantMemberDialog({ tenantId, onClose }: { tenantId: string; onClose(): void }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const create = useCreateTenantMember(tenantId);
  const idempotency = useIdempotencyKey();
  const form = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: { entraObjectId: '', displayName: '', email: '', role: 'MEMBER' },
  });
  const server = fieldErrors(create.error);
  const fieldError = (name: keyof CreateValues) => {
    const key = form.formState.errors[name]?.message;
    return key ? t(`form.validation.${key}`) : server[name];
  };
  const labels = {
    entraObjectId: t('members.field.entraObjectId'),
    displayName: t('members.field.displayName'),
    email: t('members.field.email'),
  };
  const ids = (name: string) => `member-create-${name}`;

  async function submit(values: CreateValues) {
    const created = await create.mutateAsync({
      body: {
        entraObjectId: values.entraObjectId.trim(),
        displayName: values.displayName.trim(),
        email: values.email || null,
        role: values.role,
      },
      idempotencyKey: idempotency.key,
    });
    idempotency.renew();
    notify(t('members.tenant.added', { name: created.user.displayName }));
    onClose();
  }

  return (
    <Modal title={t('members.tenant.add')} description={t('members.tenant.addHelp')} onClose={onClose}>
      <form className="form" noValidate onSubmit={form.handleSubmit((v) => submit(v).catch(() => undefined))}>
        <FormErrorSummary
          idPrefix="member-create"
          labels={labels}
          submitCount={form.formState.submitCount}
          errors={{
            entraObjectId: fieldError('entraObjectId'),
            displayName: fieldError('displayName'),
            email: fieldError('email'),
          }}
          message={create.error ? mutationMessage(create.error, t, 'members.conflict.tenantCreate') : null}
        />
        <Field
          id={ids('entraObjectId')}
          label={labels.entraObjectId}
          required
          help={t('members.field.entraObjectIdHelp')}
          error={fieldError('entraObjectId')}
        >
          <input
            id={ids('entraObjectId')}
            className="input"
            autoComplete="off"
            {...form.register('entraObjectId')}
            {...describedBy(ids('entraObjectId'), { help: true, error: fieldError('entraObjectId') })}
          />
        </Field>
        <Field id={ids('displayName')} label={labels.displayName} required error={fieldError('displayName')}>
          <input
            id={ids('displayName')}
            className="input"
            {...form.register('displayName')}
            {...describedBy(ids('displayName'), { error: fieldError('displayName') })}
          />
        </Field>
        <Field id={ids('email')} label={labels.email} error={fieldError('email')}>
          <input
            id={ids('email')}
            className="input"
            type="email"
            {...form.register('email')}
            {...describedBy(ids('email'), { error: fieldError('email') })}
          />
        </Field>
        <Field id={ids('role')} label={t('members.field.role')} required>
          <select id={ids('role')} className="select" {...form.register('role')}>
            {TENANT_ROLES.map((role) => (
              <option key={role} value={role}>
                {t(`tenant.role.${role}`)}
              </option>
            ))}
          </select>
        </Field>
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={create.isPending}>
            {t('members.tenant.addSubmit')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function AnonymizeDialog({
  tenantId,
  member,
  onClose,
}: {
  tenantId: string;
  member: TenantMember;
  onClose(): void;
}) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const anonymize = useAnonymizeTenantUser(tenantId);
  const idempotency = useIdempotencyKey();
  const form = useForm<AnonymizeValues>({ resolver: zodResolver(anonymizeSchema), defaultValues: { reason: '' } });
  const server = fieldErrors(anonymize.error);
  const reasonKey = form.formState.errors.reason?.message;
  const reasonError = reasonKey ? t(`form.validation.${reasonKey}`) : server.reason;
  const id = 'member-anonymize-reason';

  async function submit(values: AnonymizeValues) {
    await anonymize.mutateAsync({
      userId: member.id,
      body: { reason: values.reason.trim() },
      idempotencyKey: idempotency.key,
    });
    idempotency.renew();
    notify(t('members.anonymizedNotice'));
    onClose();
  }

  return (
    <Modal
      title={t('members.anonymizeTitle')}
      description={t('members.anonymizeWarning', { name: member.user.displayName })}
      onClose={onClose}
    >
      <form className="form" noValidate onSubmit={form.handleSubmit((v) => submit(v).catch(() => undefined))}>
        <FormErrorSummary
          idPrefix="member-anonymize"
          labels={{ reason: t('members.anonymizeReason') }}
          submitCount={form.formState.submitCount}
          errors={{ reason: reasonError }}
          message={anonymize.error ? mutationMessage(anonymize.error, t, 'members.conflict.anonymize') : null}
        />
        <Field id={id} label={t('members.anonymizeReason')} required help={t('members.anonymizeReasonHelp')} error={reasonError}>
          <textarea
            id={id}
            className="textarea"
            rows={3}
            {...form.register('reason')}
            {...describedBy(id, { help: true, error: reasonError })}
          />
        </Field>
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--danger" disabled={anonymize.isPending}>
            {t('members.anonymizeConfirm')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
