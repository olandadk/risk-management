import { zodResolver } from '@hookform/resolvers/zod';
import { useMemo, useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Field } from '../../components/Field';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { describedBy, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { Modal } from '../../components/Modal';
import { ConflictNotice } from '../../components/MutationError';
import { PersonPicker } from '../../components/PersonPicker';
import { useFeedback } from '../../components/feedback';
import type { TenantMember } from '../members/api';
import { programOf, useCreateUnit, useUpdateUnit, type Program, type Unit } from './api';

/** 04 ProgramCreate/ProjectCreate.code (enhedskoden indgår i Risk ID, ORG-014). */
const CODE_PATTERN = /^[A-Z0-9][A-Z0-9_-]{1,19}$/;

const createSchema = z.object({
  unitType: z.enum(['PROGRAM', 'PROJECT']),
  name: z.string().trim().min(1, 'required').max(200, 'tooLong'),
  code: z.string().regex(CODE_PATTERN, 'code'),
  programId: z.string(),
  administratorUserId: z.string().min(1, 'required'),
});
type CreateValues = z.infer<typeof createSchema>;

const editSchema = z.object({
  name: z.string().trim().min(1, 'required').max(200, 'tooLong'),
  description: z.string(),
  programId: z.string(),
  isActive: z.boolean(),
});
type EditValues = z.infer<typeof editSchema>;

function useMessage() {
  const { t } = useTranslation();
  return (key: string | undefined) => (key ? t(`form.validation.${key}`, { defaultValue: key }) : undefined);
}

interface CreateUnitDialogProps {
  tenantId: string;
  programs: Program[];
  people: TenantMember['user'][];
  onClose(): void;
}

/** UX-017 Opretformular: Type, Navn, Kode, Programtilknytning (kun projekt), Første administrator. */
export function CreateUnitDialog({ tenantId, programs, people, onClose }: CreateUnitDialogProps) {
  const { t } = useTranslation();
  const message = useMessage();
  const { notify } = useFeedback();
  const create = useCreateUnit(tenantId);
  const idempotency = useIdempotencyKey();
  const form = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: { unitType: 'PROGRAM', name: '', code: '', programId: '', administratorUserId: '' },
  });
  const unitType = useWatch({ control: form.control, name: 'unitType' });
  const server = fieldErrors(create.error);
  const errors = form.formState.errors;
  const fieldError = (name: keyof CreateValues) => message(errors[name]?.message) ?? server[name];
  const conflict = create.error && mutationMessage(create.error, t, 'unit.conflict.code');

  async function submit(values: CreateValues) {
    const common = {
      code: values.code,
      name: values.name,
      administratorUserId: values.administratorUserId,
    };
    const unit =
      values.unitType === 'PROGRAM'
        ? await create.mutateAsync({ unitType: 'PROGRAM', body: common, idempotencyKey: idempotency.key })
        : await create.mutateAsync({
            unitType: 'PROJECT',
            body: { ...common, programId: values.programId || null },
            idempotencyKey: idempotency.key,
          });
    idempotency.renew();
    notify(t('unit.created', { name: unit.name }));
    onClose();
  }

  const labels = {
    name: t('unit.field.name'),
    code: t('unit.field.code'),
    programId: t('unit.field.program'),
    administratorUserId: t('unit.field.firstAdmin'),
  };
  const ids = (name: string) => `unit-create-${name}`;

  return (
    <Modal title={t('unit.create.title')} onClose={onClose}>
      <form className="form" noValidate onSubmit={form.handleSubmit((v) => submit(v).catch(() => undefined))}>
        <FormErrorSummary
          idPrefix="unit-create"
          labels={labels}
          submitCount={form.formState.submitCount}
          errors={{
            name: fieldError('name'),
            code: fieldError('code'),
            programId: fieldError('programId'),
            administratorUserId: fieldError('administratorUserId'),
          }}
          message={conflict || null}
        />
        <fieldset className="fieldset">
          <legend className="field__label">{t('unit.field.type')}</legend>
          <div className="fieldset__options">
            {(['PROGRAM', 'PROJECT'] as const).map((type) => (
              <label key={type} className="choice">
                <input type="radio" value={type} {...form.register('unitType')} />
                {t(`unit.type.${type}`)}
              </label>
            ))}
          </div>
        </fieldset>
        <Field id={ids('name')} label={labels.name} required error={fieldError('name')}>
          <input
            id={ids('name')}
            className="input"
            {...form.register('name')}
            {...describedBy(ids('name'), { error: fieldError('name') })}
          />
        </Field>
        <Field id={ids('code')} label={labels.code} required help={t('unit.field.codeHelp')} error={fieldError('code')}>
          <input
            id={ids('code')}
            className="input"
            autoCapitalize="characters"
            {...form.register('code')}
            {...describedBy(ids('code'), { help: true, error: fieldError('code') })}
          />
        </Field>
        {unitType === 'PROJECT' ? (
          <Field id={ids('programId')} label={labels.programId} help={t('unit.field.programHelp')} error={fieldError('programId')}>
            <select
              id={ids('programId')}
              className="select"
              {...form.register('programId')}
              {...describedBy(ids('programId'), { help: true, error: fieldError('programId') })}
            >
              <option value="">{t('unit.field.noProgram')}</option>
              {programs.map((program) => (
                <option key={program.id} value={program.id}>
                  {program.code} – {program.name}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
        <Field
          id={ids('administratorUserId')}
          label={labels.administratorUserId}
          required
          error={fieldError('administratorUserId')}
        >
          <PersonPicker
            id={ids('administratorUserId')}
            people={people}
            {...form.register('administratorUserId')}
            {...describedBy(ids('administratorUserId'), { error: fieldError('administratorUserId') })}
          />
        </Field>
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={create.isPending}>
            {t('unit.create.submit')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

interface EditUnitDialogProps {
  tenantId: string;
  unit: Unit;
  programs: Program[];
  onReload(): Promise<Unit | undefined>;
  onClose(): void;
}

function editDefaults(unit: Unit): EditValues {
  return {
    name: unit.name,
    description: unit.description ?? '',
    programId: programOf(unit)?.id ?? '',
    isActive: unit.isActive,
  };
}

/** Vedligehold enhed (UX-017): navn, beskrivelse, programtilknytning og status. Koden er låst. */
export function EditUnitDialog({ tenantId, unit: initial, programs, onReload, onClose }: EditUnitDialogProps) {
  const { t } = useTranslation();
  const message = useMessage();
  const { notify } = useFeedback();
  const update = useUpdateUnit(tenantId);
  const [unit, setUnit] = useState(initial);
  const [unsaved, setUnsaved] = useState<string | null>(null);
  const defaults = useMemo(() => editDefaults(unit), [unit]);
  const form = useForm<EditValues>({ resolver: zodResolver(editSchema), defaultValues: defaults });
  const server = fieldErrors(update.error);
  const fieldError = (name: keyof EditValues) => message(form.formState.errors[name]?.message) ?? server[name];
  const conflict = isPreconditionFailed(update.error);
  const ids = (name: string) => `unit-edit-${name}`;

  async function submit(values: EditValues) {
    const body: Record<string, unknown> = {};
    if (values.name !== defaults.name) body.name = values.name;
    if (values.description !== defaults.description) body.description = values.description || null;
    if (values.isActive !== defaults.isActive) body.isActive = values.isActive;
    if (unit.unitType === 'PROJECT' && values.programId !== defaults.programId) body.programId = values.programId || null;
    if (Object.keys(body).length === 0) {
      onClose();
      return;
    }
    try {
      const saved =
        unit.unitType === 'PROGRAM'
          ? await update.mutateAsync({ unitType: 'PROGRAM', id: unit.id, version: unit.version, body })
          : await update.mutateAsync({ unitType: 'PROJECT', id: unit.id, version: unit.version, body });
      notify(t('common.saved'));
      onClose();
      return saved;
    } catch (error) {
      if (isPreconditionFailed(error)) {
        setUnsaved([values.name, values.description].filter(Boolean).join('\n'));
      }
      return undefined;
    }
  }

  async function reload() {
    const latest = await onReload();
    if (!latest) return;
    setUnit(latest);
    form.reset(editDefaults(latest));
    update.reset();
  }

  return (
    <Modal title={t('unit.edit.title', { name: unit.name })} onClose={onClose}>
      <form className="form" noValidate onSubmit={form.handleSubmit((v) => void submit(v))}>
        {conflict ? <ConflictNotice unsaved={unsaved} onReload={() => void reload()} /> : null}
        <FormErrorSummary
          idPrefix="unit-edit"
          labels={{ name: t('unit.field.name') }}
          submitCount={form.formState.submitCount}
          errors={{ name: fieldError('name') }}
          message={update.error && !conflict ? mutationMessage(update.error, t) : null}
        />
        <Field id={ids('code')} label={t('unit.field.code')} help={t('unit.field.codeLocked')}>
          <input id={ids('code')} className="input" value={unit.code} readOnly aria-describedby={`${ids('code')}-help`} />
        </Field>
        <Field id={ids('name')} label={t('unit.field.name')} required error={fieldError('name')}>
          <input
            id={ids('name')}
            className="input"
            {...form.register('name')}
            {...describedBy(ids('name'), { error: fieldError('name') })}
          />
        </Field>
        <Field id={ids('description')} label={t('unit.field.description')}>
          <textarea id={ids('description')} className="textarea" {...form.register('description')} />
        </Field>
        {unit.unitType === 'PROJECT' ? (
          <Field id={ids('programId')} label={t('unit.field.program')} error={fieldError('programId')}>
            <select id={ids('programId')} className="select" {...form.register('programId')}>
              <option value="">{t('unit.field.noProgram')}</option>
              {programs.map((program) => (
                <option key={program.id} value={program.id}>
                  {program.code} – {program.name}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
        <label className="choice">
          <input type="checkbox" {...form.register('isActive')} />
          {t('unit.field.active')}
        </label>
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={update.isPending || conflict}>
            {t('common.save')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
