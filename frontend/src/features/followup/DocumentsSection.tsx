import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { EmptyState } from '../../components/EmptyState';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { describedBy, mutationMessage } from '../../components/formHelpers';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import type { RiskDetail } from '../risks/api';
import { useFormatDate } from '../risks/helpers';
import {
  domainOf,
  isHttpsUrl,
  useCreateDocumentLink,
  useDeleteDocumentLink,
  useDocumentLinks,
  type DocumentLink,
} from './api';

/**
 * UX-012: eksterne dokumentlinks. Ingen filupload (DOC-001); kun HTTPS (DOC-002). Links åbnes i
 * ny fane med `rel="noopener noreferrer"`; domænet vises tydeligt. Kun ejerenheden skriver (F7-07).
 */
export function DocumentsSection({ risk, writable }: { risk: RiskDetail; writable: boolean }) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const links = useDocumentLinks(tenantId, risk.id);
  const remove = useDeleteDocumentLink(tenantId, risk.id);
  const [removing, setRemoving] = useState<DocumentLink | null>(null);

  async function confirmRemove() {
    if (!removing) return;
    try {
      await remove.mutateAsync({ link: removing });
      notify(t('document.removed'));
      setRemoving(null);
    } catch {
      // Vises i dialogen.
    }
  }

  return (
    <section className="panel" aria-labelledby="documents-title">
      <div className="panel__header">
        <h2 id="documents-title" className="panel__title">
          {t('document.title')}
        </h2>
      </div>
      <div className="notice" role="note">
        <p>{t('document.help')}</p>
      </div>
      {links.isPending || links.error ? (
        <QueryState query={links} />
      ) : links.data.length === 0 ? (
        <EmptyState title={t('document.empty')} body={t('document.emptyBody')} />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">{t('document.column.title')}</th>
                <th scope="col">{t('document.column.type')}</th>
                <th scope="col">{t('document.column.domain')}</th>
                <th scope="col">{t('document.column.createdBy')}</th>
                <th scope="col">{t('document.column.createdAt')}</th>
                {writable ? (
                  <th scope="col">
                    <span className="visually-hidden">{t('common.actions')}</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {links.data.map((link) => (
                <tr key={link.id}>
                  <td>
                    <a href={link.url} target="_blank" rel="noopener noreferrer">
                      {link.title} <span className="visually-hidden">{t('document.opensNewTab')}</span>
                    </a>
                  </td>
                  <td>{link.documentType ?? '–'}</td>
                  <td>{domainOf(link.url)}</td>
                  <td>{link.createdBy.displayName}</td>
                  <td>{formatDate(link.createdAt, true)}</td>
                  {writable ? (
                    <td>
                      <div className="table__actions">
                        <button
                          type="button"
                          className="button button--small"
                          aria-label={`${t('document.remove')}: ${link.title}`}
                          onClick={() => setRemoving(link)}
                        >
                          {t('document.remove')}
                        </button>
                      </div>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {writable ? <DocumentLinkForm risk={risk} /> : <p className="panel__help">{t('document.readOnly')}</p>}
      {removing ? (
        <ConfirmDialog
          title={t('document.removeTitle')}
          description={t('document.removeBody', { title: removing.title })}
          confirmLabel={t('document.remove')}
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

function DocumentLinkForm({ risk }: { risk: RiskDetail }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const create = useCreateDocumentLink(activeTenant?.id ?? '', risk.id);
  const { key, renew } = useIdempotencyKey();
  const [values, setValues] = useState({ title: '', url: '', documentType: '' });
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});
  const errors = { ...fieldErrors(create.error), ...clientErrors };

  function set(field: keyof typeof values, value: string) {
    setValues((v) => ({ ...v, [field]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const issues: Record<string, string> = {};
    if (!values.title.trim()) issues.title = t('form.validation.required');
    if (!values.url.trim()) issues.url = t('form.validation.required');
    else if (!isHttpsUrl(values.url)) issues.url = t('document.invalidUrl');
    setClientErrors(issues);
    if (Object.keys(issues).length > 0) return;
    try {
      await create.mutateAsync({
        idempotencyKey: key,
        body: {
          title: values.title.trim(),
          url: values.url.trim(),
          ...(values.documentType.trim() ? { documentType: values.documentType.trim() } : {}),
        },
      });
      renew();
      setValues({ title: '', url: '', documentType: '' });
      notify(t('document.added'));
    } catch {
      // Vises nedenfor.
    }
  }

  return (
    <form className="form" onSubmit={submit} noValidate aria-labelledby="document-add-title">
      <h3 id="document-add-title" className="card__title">
        {t('document.addTitle')}
      </h3>
      <div className="form-grid">
        <Field id="document-title" label={t('document.field.title')} required error={errors.title}>
          <input
            id="document-title"
            className="input"
            maxLength={300}
            value={values.title}
            onChange={(e) => set('title', e.target.value)}
            {...describedBy('document-title', { error: errors.title })}
          />
        </Field>
        <Field id="document-url" label={t('document.field.url')} required help={t('document.urlHelp')} error={errors.url}>
          <input
            id="document-url"
            className="input"
            type="url"
            inputMode="url"
            maxLength={2048}
            value={values.url}
            onChange={(e) => set('url', e.target.value)}
            {...describedBy('document-url', { help: true, error: errors.url })}
          />
        </Field>
        <Field id="document-documentType" label={t('document.field.documentType')} error={errors.documentType}>
          <input
            id="document-documentType"
            className="input"
            maxLength={100}
            value={values.documentType}
            onChange={(e) => set('documentType', e.target.value)}
            {...describedBy('document-documentType', { error: errors.documentType })}
          />
        </Field>
      </div>
      {create.error && Object.keys(fieldErrors(create.error)).length === 0 ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(create.error, t)}</p>
        </div>
      ) : null}
      <div className="form-actions">
        <button type="submit" className="button button--primary" disabled={create.isPending}>
          {t('document.add')}
        </button>
      </div>
    </form>
  );
}
