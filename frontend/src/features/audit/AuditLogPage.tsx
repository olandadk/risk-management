import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { EmptyState } from '../../components/EmptyState';
import { Modal } from '../../components/Modal';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { useFormatDate } from '../risks/helpers';
import { findUnit, useUnits } from '../units/api';
import { dayAfter, dayStart, useAuditEvents, type AuditEvent, type AuditQuery } from './api';

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * `/admin/audit` (UX-024): read-only tabel over tenantens auditposter, nyeste først. Filtre og
 * cursor ligger i URL'en; filtrering sker i API'et. Ingen redigering eller sletning.
 */
export function AuditLogPage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const [params, setParams] = useSearchParams();
  const [form, setForm] = useState({
    objectType: params.get('objectType') ?? '',
    objectId: params.get('objectId') ?? '',
    from: params.get('from') ?? '',
    to: params.get('to') ?? '',
  });
  const [idError, setIdError] = useState<string | undefined>();

  const query: AuditQuery = {
    limit: PAGE_SIZE,
    ...(params.get('objectType') ? { objectType: params.get('objectType') ?? undefined } : {}),
    ...(params.get('objectId') ? { objectId: params.get('objectId') ?? undefined } : {}),
    ...(params.get('from') ? { from: dayStart(params.get('from') ?? '') } : {}),
    ...(params.get('to') ? { to: dayAfter(params.get('to') ?? '') } : {}),
    ...(params.get('cursor') ? { cursor: params.get('cursor') ?? undefined } : {}),
  };
  const events = useAuditEvents(tenantId, query);

  function apply(event: FormEvent) {
    event.preventDefault();
    if (form.objectId.trim() && !UUID.test(form.objectId.trim())) {
      setIdError(t('audit.invalidObjectId'));
      return;
    }
    setIdError(undefined);
    const next = new URLSearchParams();
    for (const [key, value] of Object.entries(form)) if (value.trim()) next.set(key, value.trim());
    setParams(next);
  }

  function clear() {
    setForm({ objectType: '', objectId: '', from: '', to: '' });
    setParams({});
  }

  const items = events.data?.items ?? [];
  const filtered = ['objectType', 'objectId', 'from', 'to'].some((k) => params.get(k));

  return (
    <>
      <PageHeader title={t('audit.title')} help={t('audit.help')} breadcrumb={[activeTenant?.name, t('audit.title')]} />
      <form className="toolbar" onSubmit={apply} noValidate aria-label={t('audit.filters')}>
        <div className="field">
          <label className="field__label" htmlFor="audit-objectType">
            {t('audit.column.objectType')}
          </label>
          <input
            id="audit-objectType"
            className="input"
            maxLength={100}
            value={form.objectType}
            onChange={(e) => setForm((f) => ({ ...f, objectType: e.target.value }))}
          />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="audit-objectId">
            {t('audit.column.objectId')}
          </label>
          <input
            id="audit-objectId"
            className="input"
            value={form.objectId}
            aria-invalid={idError ? true : undefined}
            aria-describedby={idError ? 'audit-objectId-error' : undefined}
            onChange={(e) => setForm((f) => ({ ...f, objectId: e.target.value }))}
          />
          {idError ? (
            <span id="audit-objectId-error" className="field__error">
              {idError}
            </span>
          ) : null}
        </div>
        <div className="field">
          <label className="field__label" htmlFor="audit-from">
            {t('audit.from')}
          </label>
          <input
            id="audit-from"
            className="input"
            type="date"
            value={form.from}
            onChange={(e) => setForm((f) => ({ ...f, from: e.target.value }))}
          />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="audit-to">
            {t('audit.to')}
          </label>
          <input
            id="audit-to"
            className="input"
            type="date"
            value={form.to}
            onChange={(e) => setForm((f) => ({ ...f, to: e.target.value }))}
          />
        </div>
        <button type="submit" className="button">
          {t('audit.apply')}
        </button>
        {filtered ? (
          <button type="button" className="button button--ghost" onClick={clear}>
            {t('audit.clear')}
          </button>
        ) : null}
      </form>
      {events.isPending || (events.error && !events.data) ? (
        <QueryState query={events} />
      ) : items.length === 0 ? (
        <EmptyState title={t('audit.empty')} body={t('audit.emptyBody')} />
      ) : (
        <section className="panel" aria-labelledby="audit-table-title">
          <h2 id="audit-table-title" className="visually-hidden">
            {t('audit.title')}
          </h2>
          <AuditTable events={items} />
          <div className="form-actions">
            {params.get('cursor') ? (
              <button
                type="button"
                className="button"
                onClick={() => {
                  const next = new URLSearchParams(params);
                  next.delete('cursor');
                  setParams(next);
                }}
              >
                {t('risk.register.firstPage')}
              </button>
            ) : null}
            {events.data?.meta.hasMore && events.data.meta.nextCursor ? (
              <button
                type="button"
                className="button"
                onClick={() => {
                  const next = new URLSearchParams(params);
                  next.set('cursor', events.data?.meta.nextCursor ?? '');
                  setParams(next);
                }}
              >
                {t('risk.register.nextPage')}
              </button>
            ) : null}
          </div>
        </section>
      )}
    </>
  );
}

/** Tabel genbrugt af UX-024 og UX-013 Auditspor. UUID'er vises kun i detaljevisningen. */
export function AuditTable({ events, showUnit = true }: { events: AuditEvent[]; showUnit?: boolean }) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const units = useUnits(showUnit ? activeTenant?.id : undefined);
  const [open, setOpen] = useState<AuditEvent | null>(null);

  return (
    <>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t('audit.column.occurredAt')}</th>
              <th scope="col">{t('audit.column.actor')}</th>
              <th scope="col">{t('audit.column.action')}</th>
              <th scope="col">{t('audit.column.objectType')}</th>
              {showUnit ? <th scope="col">{t('audit.column.unit')}</th> : null}
              <th scope="col">
                <span className="visually-hidden">{t('common.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => {
              const unit = findUnit(units.data, event.unitId);
              return (
                <tr key={event.id}>
                  <td>{formatDate(event.occurredAt, true)}</td>
                  <td>{event.actor?.displayName ?? t('audit.system')}</td>
                  <td>
                    <code>{event.action}</code>
                  </td>
                  <td>{event.objectType}</td>
                  {showUnit ? <td>{unit ? `${unit.code} · ${unit.name}` : event.unitId ? t('audit.unknownUnit') : '–'}</td> : null}
                  <td>
                    <div className="table__actions">
                      <button
                        type="button"
                        className="button button--small"
                        aria-label={t('audit.detailsFor', { action: event.action, date: formatDate(event.occurredAt, true) })}
                        onClick={() => setOpen(event)}
                      >
                        {t('audit.details')}
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {open ? <AuditDetail event={open} onClose={() => setOpen(null)} /> : null}
    </>
  );
}

function AuditDetail({ event, onClose }: { event: AuditEvent; onClose(): void }) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const rows: [string, string][] = [
    [t('audit.column.occurredAt'), formatDate(event.occurredAt, true)],
    [t('audit.column.actor'), event.actor?.displayName ?? t('audit.system')],
    [t('audit.column.action'), event.action],
    [t('audit.column.objectType'), event.objectType],
    [t('audit.column.objectId'), event.objectId],
    [t('audit.column.unitId'), event.unitId ?? '–'],
    [t('audit.column.correlationId'), event.correlationId || '–'],
  ];
  return (
    <Modal title={t('audit.detailTitle', { action: event.action })} onClose={onClose}>
      <dl className="detail-list detail-list--compact">
        {rows.map(([label, value]) => (
          <div key={label} className="detail-list__row">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <h3 className="card__title">{t('audit.before')}</h3>
      <pre className="audit-json">{event.before ? JSON.stringify(event.before, null, 2) : '–'}</pre>
      <h3 className="card__title">{t('audit.after')}</h3>
      <pre className="audit-json">{event.after ? JSON.stringify(event.after, null, 2) : '–'}</pre>
      <div className="form-actions">
        <button type="button" className="button" onClick={onClose}>
          {t('common.close')}
        </button>
      </div>
    </Modal>
  );
}
