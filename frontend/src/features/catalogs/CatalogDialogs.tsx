import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Field } from '../../components/Field';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { describedBy, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { Modal } from '../../components/Modal';
import { ConflictNotice } from '../../components/MutationError';
import { useFeedback } from '../../components/feedback';
import {
  useCreateCatalogItem,
  useUpdateCatalogItem,
  type CatalogItem,
  type CatalogKind,
  type CatalogScope,
} from './api';

const schema = z.object({
  name: z.string().trim().min(1, 'required').max(200, 'tooLong'),
  description: z.string(),
  parentTenantCategoryId: z.string(),
});
type Values = z.infer<typeof schema>;

interface CatalogFormDialogProps {
  tenantId: string;
  kind: CatalogKind;
  scope: CatalogScope;
  /** Eksisterende element ved redigering; ellers oprettes et nyt i `scope`. */
  item?: CatalogItem;
  /** Aktive fælles kategorier, der kan vælges som overordnet (kun lokale kategorier, F5-07). */
  parents: CatalogItem[];
  onReload(): void;
  onClose(): void;
}

/** Opret/redigér Risk Objective eller kategori (UX-019/UX-020). */
export function CatalogFormDialog({ tenantId, kind, scope, item, parents, onReload, onClose }: CatalogFormDialogProps) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const create = useCreateCatalogItem(tenantId, kind, scope);
  const update = useUpdateCatalogItem(tenantId, kind);
  const idempotency = useIdempotencyKey();
  const mutation = item ? update : create;
  const local = item ? item.scopeType !== 'TENANT' : scope.type === 'unit';
  const withParent = kind === 'categories' && local;
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: item?.name ?? '',
      description: item?.description ?? '',
      parentTenantCategoryId: item?.parentTenantCategoryId ?? '',
    },
  });
  const server = fieldErrors(mutation.error);
  const errors = form.formState.errors;
  const message = (key: string | undefined) => (key ? t(`form.validation.${key}`, { defaultValue: key }) : undefined);
  const fieldError = (name: keyof Values) => message(errors[name]?.message) ?? server[name];
  const stale = isPreconditionFailed(mutation.error);
  const problem = mutation.error && !stale ? mutationMessage(mutation.error, t, 'catalog.conflict.name') : null;

  async function submit(values: Values) {
    const description = values.description.trim() ? values.description.trim() : null;
    const parentTenantCategoryId = withParent ? values.parentTenantCategoryId || null : undefined;
    if (item) {
      await update.mutateAsync({
        item,
        body: { name: values.name.trim(), description, ...(withParent ? { parentTenantCategoryId } : {}) },
      });
      notify(t('common.saved'));
    } else {
      const created = await create.mutateAsync({
        body: { name: values.name.trim(), description, parentTenantCategoryId },
        idempotencyKey: idempotency.key,
      });
      idempotency.renew();
      notify(t('catalog.created', { name: created.name }));
    }
    onClose();
  }

  const labels = {
    name: t('catalog.field.name'),
    description: t('catalog.field.description'),
    parentTenantCategoryId: t('catalog.field.parent'),
  };
  const id = (name: string) => `catalog-form-${name}`;
  const title = item ? t('catalog.editTitle', { name: item.name }) : t(`catalog.${kind}.create`);

  return (
    <Modal title={title} onClose={onClose}>
      <form className="form" noValidate onSubmit={form.handleSubmit((v) => submit(v).catch(() => undefined))}>
        {stale ? (
          <ConflictNotice
            unsaved={form.getValues('name')}
            onReload={() => {
              onReload();
              onClose();
            }}
          />
        ) : null}
        <FormErrorSummary
          idPrefix="catalog-form"
          labels={labels}
          submitCount={form.formState.submitCount}
          errors={{
            name: fieldError('name'),
            description: fieldError('description'),
            parentTenantCategoryId: fieldError('parentTenantCategoryId'),
          }}
          message={problem}
        />
        <Field id={id('name')} label={labels.name} required error={fieldError('name')}>
          <input
            id={id('name')}
            className="input"
            {...form.register('name')}
            {...describedBy(id('name'), { error: fieldError('name') })}
          />
        </Field>
        <Field id={id('description')} label={labels.description} error={fieldError('description')}>
          <textarea
            id={id('description')}
            className="textarea"
            rows={3}
            {...form.register('description')}
            {...describedBy(id('description'), { error: fieldError('description') })}
          />
        </Field>
        {withParent ? (
          <Field
            id={id('parentTenantCategoryId')}
            label={labels.parentTenantCategoryId}
            help={t('catalog.field.parentHelp')}
            error={fieldError('parentTenantCategoryId')}
          >
            <select
              id={id('parentTenantCategoryId')}
              className="select"
              {...form.register('parentTenantCategoryId')}
              {...describedBy(id('parentTenantCategoryId'), {
                help: true,
                error: fieldError('parentTenantCategoryId'),
              })}
            >
              <option value="">{t('catalog.field.noParent')}</option>
              {parents.map((parent) => (
                <option key={parent.id} value={parent.id}>
                  {parent.name}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            {t('common.cancel')}
          </button>
          <button type="submit" className="button button--primary" disabled={mutation.isPending}>
            {t(item ? 'common.save' : 'catalog.createAction')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
