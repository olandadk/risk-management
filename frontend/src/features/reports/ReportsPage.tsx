/**
 * UX-015 Rapporter (05 §7.15, flow 8.8, UX-A32–UX-A34). Ingen filtre: omfanget er altid alle
 * enhedens aktiverede, ikke-slettede, ejede risici (REP-002–REP-004). Generering er synkron;
 * siden viser ventetilstand og fejl med »Prøv igen« og starter download direkte (05 §13.4).
 * Ingen rapporthistorik (F10-14: ingen gemte artefakter, intet endpoint).
 */
import { useId, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useOutletContext } from 'react-router';
import { ApiProblemError } from '../../api/problem';
import { mutationMessage } from '../../components/formHelpers';
import { PageHeader } from '../../components/PageHeader';
import { useSession } from '../../contexts/session';
import { useTenantConfig } from '../tenants/useTenantConfig';
import type { UnitOutletContext } from '../units/UnitLayout';
import { downloadBlob, REPORT_FORMATS, useGenerateReport, type Language, type ReportFormat } from './api';
import { BrandingPreview } from './BrandingPreview';

export function ReportsPage() {
  const { t, i18n } = useTranslation();
  const id = useId();
  const { unit } = useOutletContext<UnitOutletContext>();
  const { activeTenant, me } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const tenant = useTenantConfig(tenantId);
  const generate = useGenerateReport(tenantId, { unitType: unit.unitType, unitId: unit.id });
  const [format, setFormat] = useState<ReportFormat>('PDF');
  const [language, setLanguage] = useState<Language>(
    me?.preferredLanguage ?? (i18n.language === 'en' ? 'en' : 'da'),
  );
  // Samme brugerhandling genbruger nøglen ved »Prøv igen« (05 §13.1); ændrede valg giver ny.
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());
  const [downloaded, setDownloaded] = useState<string | null>(null);
  const unitLabel = `${t(`unit.type.${unit.unitType}`)} ${unit.code} · ${unit.name}`;

  function change(next: () => void) {
    next();
    generate.reset();
    setDownloaded(null);
    setIdempotencyKey(crypto.randomUUID());
  }

  function run() {
    setDownloaded(null);
    generate.mutate(
      { body: { format, language }, idempotencyKey },
      {
        onSuccess: ({ blob, fileName }) => {
          downloadBlob(blob, fileName);
          setDownloaded(fileName);
          setIdempotencyKey(crypto.randomUUID());
        },
      },
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    run();
  }

  const conflict = generate.error instanceof ApiProblemError && generate.error.kind === 'conflict';

  return (
    <section className="page reports-page">
      <PageHeader title={t('report.title')} help={t('report.help')} breadcrumb={[activeTenant?.name, unit.name]} />
      <div className="reports-layout">
        <form className="card report-form" onSubmit={submit} aria-labelledby={`${id}-form`}>
          <h2 id={`${id}-form`}>{t('report.form.title')}</h2>
          <div className="report-form__field">
            <span className="report-form__label" id={`${id}-unit`}>
              {t('report.form.unit')}
            </span>
            <span aria-labelledby={`${id}-unit`} className="report-form__readonly">
              {unitLabel}
            </span>
          </div>
          <fieldset className="report-form__field">
            <legend className="report-form__label">{t('report.form.format')}</legend>
            <div className="report-form__options">
              {REPORT_FORMATS.map((value) => (
                <label key={value} className="report-form__option">
                  <input
                    type="radio"
                    name={`${id}-format`}
                    value={value}
                    checked={format === value}
                    onChange={() => change(() => setFormat(value))}
                  />
                  {t(`report.format.${value}`)}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="report-form__field">
            <label className="report-form__label" htmlFor={`${id}-language`}>
              {t('report.form.language')}
            </label>
            <select
              id={`${id}-language`}
              value={language}
              onChange={(event) => change(() => setLanguage(event.target.value as Language))}
            >
              <option value="da">{t('report.languages.da')}</option>
              <option value="en">{t('report.languages.en')}</option>
            </select>
          </div>
          <div className="report-scope">
            <h3>{t('report.scope.title')}</h3>
            <p>{t('report.scope.body')}</p>
          </div>
          {generate.isPending ? (
            <p className="notice" role="status">
              {t('report.generating')}
            </p>
          ) : null}
          {downloaded ? (
            <p className="notice" role="status">
              {t('report.downloaded', { fileName: downloaded })}
            </p>
          ) : null}
          {generate.error ? (
            <div className="notice notice--error" role="alert">
              <p>{conflict ? t('report.conflict') : mutationMessage(generate.error, t)}</p>
              {conflict ? null : (
                <div className="notice__actions">
                  <button type="button" className="button" onClick={run}>
                    {t('report.retry')}
                  </button>
                </div>
              )}
            </div>
          ) : null}
          <div className="form-actions">
            <button type="submit" className="button button--primary" disabled={generate.isPending || !tenantId}>
              {generate.isPending ? t('report.generatingShort') : t('report.generate')}
            </button>
          </div>
        </form>

        <div className="report-side">
          <section className="card" aria-labelledby={`${id}-contents`}>
            <h2 id={`${id}-contents`}>{t('report.contents.title')}</h2>
            <ol className="report-contents">
              <li>{t('report.contents.overview')}</li>
              <li>{t('report.contents.details')}</li>
              <li>{t('report.contents.overflow')}</li>
            </ol>
          </section>
          <section className="card" aria-labelledby={`${id}-branding`}>
            <h2 id={`${id}-branding`}>{t('report.branding.title')}</h2>
            <BrandingPreview
              tenantName={tenant.data?.name ?? activeTenant?.name ?? ''}
              primaryColor={tenant.data?.branding.primaryColor}
              unitLabel={unitLabel}
            />
            <p className="report-hint">{t('report.branding.noLogo')}</p>
          </section>
        </div>
      </div>
    </section>
  );
}
