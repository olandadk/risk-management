/**
 * UX-014 Excel-import som firetrinsguide (05 §7.14, flow 8.7, UX-A28–UX-A31).
 *
 * `/u/:unitId/imports/new` starter ved trin 1; efter preview skiftes til
 * `/u/:unitId/imports/:batchId`, som genindlæser batchen via `getImportPreview`. Alle tal,
 * problemer og rækker kommer fra API'et; klienten validerer kun filtypen (05 UX-014 trin 1).
 */
import { useId, useMemo, useState, type DragEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useOutletContext, useParams } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { ApiProblemError } from '../../api/problem';
import { Badge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { mutationMessage } from '../../components/formHelpers';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { queryKeys, useSession } from '../../contexts/session';
import { useCatalog, type CatalogItem, type CatalogKind } from '../catalogs/api';
import type { UnitOutletContext } from '../units/UnitLayout';
import {
  groupIssues,
  formatBytes,
  isXlsx,
  MAX_IMPORT_BYTES,
  useConfirmImport,
  useDownloadTemplate,
  useImportPreview,
  usePreviewImport,
  XLSX_EXTENSION,
  XLSX_MEDIA_TYPE,
  type CatalogResolution,
  type ImportIssue,
  type ImportPreview,
  type ImportResult,
  type Language,
} from './api';

type Step = 1 | 2 | 3 | 4;
const STEPS: readonly Step[] = [1, 2, 3, 4];

/** Brugerens valg for én ukendt katalogværdi: `''` = ikke valgt, `local` eller et katalog-ID. */
type Choice = string;
type Choices = Record<string, Choice>;
const CREATE_LOCAL = 'local';

function normalize(value: string): string {
  return value.trim().replace(/\s+/g, ' ').toLocaleLowerCase();
}

function resolutions(values: readonly string[], choices: Choices): CatalogResolution[] {
  return values.map((value) => {
    const choice = choices[value];
    return choice === CREATE_LOCAL
      ? { sourceValue: value, resolution: 'CREATE_LOCAL' }
      : { sourceValue: value, resolution: 'MAP_EXISTING', targetId: choice };
  });
}

export function ImportWizardPage() {
  const { t } = useTranslation();
  const { batchId } = useParams();
  const { unit } = useOutletContext<UnitOutletContext>();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const batch = useImportPreview(tenantId, batchId);

  return (
    <section className="page import-wizard">
      <PageHeader
        title={t('import.title')}
        help={t('import.help')}
        breadcrumb={[activeTenant?.name, unit.name]}
      />
      {batchId ? (
        batch.data ? (
          <BatchSteps key={batch.data.batchId} preview={batch.data} />
        ) : (
          <QueryState query={batch} lines={4} />
        )
      ) : (
        <>
          <ImportStepper current={1} />
          <UploadStep />
        </>
      )}
    </section>
  );
}

export function ImportStepper({ current }: { current: Step }) {
  const { t } = useTranslation();
  return (
    <ol className="import-stepper" aria-label={t('import.steps.label')}>
      {STEPS.map((step) => (
        <li
          key={step}
          className={`import-stepper__step${step === current ? ' is-current' : ''}${step < current ? ' is-done' : ''}`}
          aria-current={step === current ? 'step' : undefined}
        >
          <span className="import-stepper__number" aria-hidden="true">
            {step}
          </span>
          <span className="import-stepper__label">{t(`import.steps.${step}`)}</span>
        </li>
      ))}
    </ol>
  );
}

// --------------------------------------------------------------------------- trin 1

function UploadStep() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { unit } = useOutletContext<UnitOutletContext>();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const inputId = useId();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());
  const [language, setLanguage] = useState<Language>(i18n.language === 'en' ? 'en' : 'da');
  const preview = usePreviewImport(tenantId, { unitType: unit.unitType, unitId: unit.id });
  const template = useDownloadTemplate(tenantId);

  function choose(candidate: File | undefined) {
    preview.reset();
    if (!candidate) return;
    if (!isXlsx(candidate)) {
      setFile(null);
      setFileError(t('import.upload.wrongType'));
      return;
    }
    if (candidate.size > MAX_IMPORT_BYTES) {
      setFile(null);
      setFileError(t('import.upload.tooLarge'));
      return;
    }
    setFileError(null);
    setFile(candidate);
    // Ny fil = ny brugerhandling; retry af samme fil genbruger nøglen (05 §13.1).
    setIdempotencyKey(crypto.randomUUID());
  }

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    if (event.dataTransfer.files.length > 1) {
      setFileError(t('import.upload.oneFile'));
      return;
    }
    choose(event.dataTransfer.files[0]);
  }

  function download() {
    template.mutate(language, {
      onSuccess: (blob) => {
        if (typeof URL.createObjectURL !== 'function') return;
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = t('import.template.fileName');
        link.click();
        URL.revokeObjectURL(url);
      },
    });
  }

  function submit() {
    if (!file) return;
    preview.mutate(
      { file, idempotencyKey },
      {
        onSuccess: (result) => {
          queryClient.setQueryData(queryKeys.importBatch(tenantId, result.batchId), result);
          void navigate(`/u/${unit.id}/imports/${result.batchId}`, { replace: true });
        },
      },
    );
  }

  return (
    <div className="import-step">
      <section className="card import-template" aria-labelledby={`${inputId}-template`}>
        <h2 id={`${inputId}-template`}>{t('import.template.title')}</h2>
        <p>{t('import.template.body')}</p>
        <div className="import-template__actions">
          <label htmlFor={`${inputId}-language`}>{t('import.template.language')}</label>
          <select
            id={`${inputId}-language`}
            value={language}
            onChange={(event) => setLanguage(event.target.value as Language)}
          >
            <option value="da">{t('import.template.languages.da')}</option>
            <option value="en">{t('import.template.languages.en')}</option>
          </select>
          <button type="button" className="button" onClick={download} disabled={template.isPending}>
            {template.isPending ? t('import.template.downloading') : t('import.template.download')}
          </button>
        </div>
        {template.error ? (
          <p className="form-error" role="alert">
            {mutationMessage(template.error, t)}
          </p>
        ) : null}
      </section>

      <label
        htmlFor={inputId}
        className={`import-dropzone${dragging ? ' is-dragging' : ''}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <span className="import-dropzone__title">{t('import.upload.title')}</span>
        <span className="import-dropzone__hint">{t('import.upload.hint')}</span>
        <input
          id={inputId}
          className="import-dropzone__input"
          type="file"
          accept={`${XLSX_EXTENSION},${XLSX_MEDIA_TYPE}`}
          onChange={(event) => choose(event.target.files?.[0])}
        />
      </label>
      {file ? (
        <p className="import-file" data-testid="import-file">
          <strong>{file.name}</strong> · {formatBytes(file.size, i18n.language)}
        </p>
      ) : null}
      {fileError ? (
        <p className="form-error" role="alert">
          {fileError}
        </p>
      ) : null}
      {preview.error ? <RetryNotice error={preview.error} onRetry={submit} /> : null}

      <div className="form-actions">
        <button type="button" className="button button--primary" disabled={!file || preview.isPending} onClick={submit}>
          {preview.isPending ? t('import.upload.validating') : t('import.upload.submit')}
        </button>
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- trin 2–4

function BatchSteps({ preview }: { preview: ImportPreview }) {
  const { t } = useTranslation();
  const { unit } = useOutletContext<UnitOutletContext>();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const scope = { type: 'unit' as const, unitType: unit.unitType, unitId: unit.id };
  const hasUnknown = (preview.unknownObjectives?.length ?? 0) + (preview.unknownCategories?.length ?? 0) > 0;
  const objectives = useCatalog(tenantId, 'objectives', scope, { enabled: hasUnknown });
  const categories = useCatalog(tenantId, 'categories', scope, { enabled: hasUnknown });
  const [step, setStep] = useState<Step>(2);
  const [objectiveChoices, setObjectiveChoices] = useState<Choices>({});
  const [categoryChoices, setCategoryChoices] = useState<Choices>({});
  const [acceptDuplicate, setAcceptDuplicate] = useState(false);
  const [result, setResult] = useState<ImportResult | null>(null);

  const unknownObjectives = preview.unknownObjectives ?? [];
  const unknownCategories = preview.unknownCategories ?? [];
  const resolved =
    unknownObjectives.every((value) => objectiveChoices[value]) &&
    unknownCategories.every((value) => categoryChoices[value]);
  const { errors } = groupIssues(preview.issues);
  const blocked = errors.length > 0;

  if (result) {
    return (
      <>
        <ImportStepper current={4} />
        <ResultPanel result={result} />
      </>
    );
  }

  return (
    <>
      <ImportStepper current={step} />
      <FileSummary preview={preview} />
      {!preview.canConfirm && !blocked ? (
        <div className="notice" role="status">
          <p>{t('import.notConfirmable')}</p>
          <div className="notice__actions">
            <Link className="button" to={`/u/${unit.id}/imports/new`}>
              {t('import.startOver')}
            </Link>
          </div>
        </div>
      ) : null}

      {step === 2 ? (
        <div className="import-step">
          <IssueGroups preview={preview} />
          {unknownObjectives.length + unknownCategories.length > 0 ? (
            <section className="card" aria-labelledby="import-unknown">
              <h2 id="import-unknown">{t('import.unknown.title')}</h2>
              <p>{t('import.unknown.help')}</p>
              <CatalogResolutions
                kind="objectives"
                values={unknownObjectives}
                items={objectives.data}
                choices={objectiveChoices}
                onChange={setObjectiveChoices}
              />
              <CatalogResolutions
                kind="categories"
                values={unknownCategories}
                items={categories.data}
                choices={categoryChoices}
                onChange={setCategoryChoices}
              />
            </section>
          ) : null}
          <div className="form-actions">
            <Link className="button" to={`/u/${unit.id}/imports/new`}>
              {blocked ? t('import.uploadFixed') : t('import.startOver')}
            </Link>
            <button
              type="button"
              className="button button--primary"
              disabled={blocked || !resolved || !preview.canConfirm}
              onClick={() => setStep(3)}
            >
              {t('import.next')}
            </button>
          </div>
          {!blocked && !resolved ? <p className="import-hint">{t('import.unknown.required')}</p> : null}
        </div>
      ) : null}

      {step === 3 ? (
        <div className="import-step">
          <PreviewSummary
            preview={preview}
            localObjectives={unknownObjectives.filter((value) => objectiveChoices[value] === CREATE_LOCAL)}
            localCategories={unknownCategories.filter((value) => categoryChoices[value] === CREATE_LOCAL)}
          />
          {preview.isDuplicate ? (
            <DuplicateWarning accepted={acceptDuplicate} onAccept={() => setAcceptDuplicate(true)} />
          ) : null}
          <PreviewRows rows={preview.rows} />
          <div className="form-actions">
            <button type="button" className="button" onClick={() => setStep(2)}>
              {t('import.back')}
            </button>
            <button
              type="button"
              className="button button--primary"
              disabled={preview.isDuplicate && !acceptDuplicate}
              onClick={() => setStep(4)}
            >
              {t('import.next')}
            </button>
          </div>
        </div>
      ) : null}

      {step === 4 ? (
        <ConfirmStep
          preview={preview}
          body={{
            acceptDuplicate,
            objectiveResolutions: resolutions(unknownObjectives, objectiveChoices),
            categoryResolutions: resolutions(unknownCategories, categoryChoices),
          }}
          onBack={() => setStep(3)}
          onDone={setResult}
        />
      ) : null}
    </>
  );
}

function FileSummary({ preview }: { preview: ImportPreview }) {
  const { t, i18n } = useTranslation();
  const expires = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(preview.expiresAt),
  );
  return (
    <p className="import-file">
      <strong>{preview.fileName}</strong> · {t('import.expires', { time: expires })}
    </p>
  );
}

function issueText(issue: ImportIssue, t: ReturnType<typeof useTranslation>['t']): string {
  return t(`import.issue.${issue.code}`, { defaultValue: issue.message });
}

function IssueTable({ issues }: { issues: readonly ImportIssue[] }) {
  const { t } = useTranslation();
  return (
    <div className="table-wrap">
      <table className="table import-issues">
        <thead>
          <tr>
            <th scope="col">{t('import.issues.sheet')}</th>
            <th scope="col">{t('import.issues.row')}</th>
            <th scope="col">{t('import.issues.column')}</th>
            <th scope="col">{t('import.issues.message')}</th>
          </tr>
        </thead>
        <tbody>
          {issues.map((issue, index) => (
            <tr key={`${issue.code}-${issue.sheet ?? ''}-${issue.row ?? ''}-${issue.column ?? ''}-${index}`}>
              <td>{issue.sheet ?? '–'}</td>
              <td>{issue.row ?? '–'}</td>
              <td>{issue.column ?? '–'}</td>
              <td>{issueText(issue, t)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function IssueGroups({ preview }: { preview: ImportPreview }) {
  const { t } = useTranslation();
  const { errors, warnings } = groupIssues(preview.issues);
  return (
    <>
      <IssueGroup id="import-errors" title={t('import.issues.errors', { count: errors.length })} tone="error">
        {errors.length ? <IssueTable issues={errors} /> : <p>{t('import.issues.noErrors')}</p>}
      </IssueGroup>
      <IssueGroup id="import-warnings" title={t('import.issues.warnings', { count: warnings.length })}>
        {warnings.length ? <IssueTable issues={warnings} /> : <p>{t('import.issues.noWarnings')}</p>}
      </IssueGroup>
    </>
  );
}

function IssueGroup({
  id,
  title,
  tone,
  children,
}: {
  id: string;
  title: string;
  tone?: 'error';
  children: ReactNode;
}) {
  return (
    <section className={`card import-issue-group${tone ? ` import-issue-group--${tone}` : ''}`} aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
}

function CatalogResolutions({
  kind,
  values,
  items,
  choices,
  onChange,
}: {
  kind: CatalogKind;
  values: readonly string[];
  items: CatalogItem[] | undefined;
  choices: Choices;
  onChange(choices: Choices): void;
}) {
  const { t } = useTranslation();
  const active = useMemo(() => (items ?? []).filter((item) => item.isActive), [items]);
  if (values.length === 0) return null;
  return (
    <fieldset className="import-resolutions">
      <legend>{t(`import.unknown.${kind}`)}</legend>
      {values.map((value) => {
        // Flere eksisterende poster med samme navn (IMP-017): kun eksplicit match er tilladt.
        const ambiguous = active.filter((item) => normalize(item.name) === normalize(value)).length > 1;
        const id = `resolve-${kind}-${normalize(value).replace(/[^a-z0-9æøå]+/g, '-')}`;
        return (
          <div className="import-resolution" key={value}>
            <label htmlFor={id}>
              <span className="import-resolution__value">{value}</span>
              {ambiguous ? <span className="import-resolution__note">{t('import.unknown.ambiguous')}</span> : null}
            </label>
            <select
              id={id}
              value={choices[value] ?? ''}
              onChange={(event) => onChange({ ...choices, [value]: event.target.value })}
            >
              <option value="">{t('import.unknown.choose')}</option>
              {ambiguous ? null : <option value={CREATE_LOCAL}>{t('import.unknown.createLocal')}</option>}
              <optgroup label={t('import.unknown.mapExisting')}>
                {active.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </optgroup>
            </select>
          </div>
        );
      })}
    </fieldset>
  );
}

function PreviewSummary({
  preview,
  localObjectives,
  localCategories,
}: {
  preview: ImportPreview;
  localObjectives: readonly string[];
  localCategories: readonly string[];
}) {
  const { t } = useTranslation();
  const { errors, warnings } = groupIssues(preview.issues);
  const tiles: [string, number][] = [
    [t('import.summary.risks'), preview.riskCount],
    [t('import.summary.actions'), preview.actionCount],
    [t('import.summary.drafts'), preview.draftCount],
    [t('import.summary.activated'), preview.riskCount - preview.draftCount],
    [t('import.summary.warnings'), warnings.length],
    [t('import.summary.errors'), errors.length],
  ];
  const local = [...localObjectives, ...localCategories];
  return (
    <section className="card" aria-labelledby="import-summary">
      <h2 id="import-summary">{t('import.summary.title')}</h2>
      <dl className="import-summary">
        {tiles.map(([label, value]) => (
          <div key={label} className="import-summary__item">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {local.length ? (
        <>
          <h3>{t('import.summary.localItems')}</h3>
          <ul>
            {localObjectives.map((value) => (
              <li key={`o-${value}`}>
                {t('import.summary.localObjective')}: {value}
              </li>
            ))}
            {localCategories.map((value) => (
              <li key={`c-${value}`}>
                {t('import.summary.localCategory')}: {value}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}

function DuplicateWarning({ accepted, onAccept }: { accepted: boolean; onAccept(): void }) {
  const { t } = useTranslation();
  const { unit } = useOutletContext<UnitOutletContext>();
  return (
    <div className="notice notice--error" role="alert">
      <p>{t('import.duplicate.message')}</p>
      {accepted ? (
        <p>
          <strong>{t('import.duplicate.accepted')}</strong>
        </p>
      ) : (
        <div className="notice__actions">
          <Link className="button" to={`/u/${unit.id}/risks`}>
            {t('common.cancel')}
          </Link>
          <button type="button" className="button button--primary" onClick={onAccept}>
            {t('import.duplicate.continue')}
          </button>
        </div>
      )}
    </div>
  );
}

function PreviewRows({ rows }: { rows: ImportPreview['rows'] }) {
  const { t } = useTranslation();
  return (
    <section className="card" aria-labelledby="import-rows">
      <h2 id="import-rows">{t('import.rows.heading')}</h2>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">{t('import.rows.reference')}</th>
              <th scope="col">{t('import.rows.title')}</th>
              <th scope="col">{t('common.status')}</th>
              <th scope="col">{t('import.rows.objective')}</th>
              <th scope="col">{t('import.rows.category')}</th>
              <th scope="col">{t('import.rows.inherent')}</th>
              <th scope="col">{t('import.rows.residual')}</th>
              <th scope="col">{t('import.rows.target')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.rowNumber}>
                <td>{row.importReference ?? '–'}</td>
                <td className="table__primary">{row.title}</td>
                <td>
                  <Badge tone={row.willBeDraft ? 'muted' : 'neutral'}>
                    {t(`risk.status.${row.willBeDraft ? 'DRAFT' : (row.status ?? 'OPEN')}`)}
                  </Badge>
                </td>
                <td>{row.objectiveName ?? '–'}</td>
                <td>{row.categoryName ?? '–'}</td>
                <td>{row.inherentScore ?? '–'}</td>
                <td>{row.residualScore ?? '–'}</td>
                <td>{row.targetScore ?? '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function ConfirmStep({
  preview,
  body,
  onBack,
  onDone,
}: {
  preview: ImportPreview;
  body: Parameters<ReturnType<typeof useConfirmImport>['mutate']>[0]['body'];
  onBack(): void;
  onDone(result: ImportResult): void;
}) {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const confirm = useConfirmImport(activeTenant?.id ?? '', preview.batchId);
  const [open, setOpen] = useState(false);
  // Retry af samme bekræftelse genbruger nøglen (05 §13.1). Trin 4 afmonteres, når brugeren går
  // tilbage for at ændre valg, så ændrede valg altid får en ny nøgle.
  const [idempotencyKey] = useState(() => crypto.randomUUID());

  function run() {
    confirm.mutate(
      { body, idempotencyKey },
      {
        onSuccess: (result) => {
          setOpen(false);
          onDone(result);
        },
        onError: () => setOpen(false),
      },
    );
  }

  return (
    <div className="import-step">
      <section className="card" aria-labelledby="import-confirm">
        <h2 id="import-confirm">{t('import.confirm.title')}</h2>
        <p>
          {t('import.confirm.body', {
            risks: preview.riskCount,
            actions: preview.actionCount,
            drafts: preview.draftCount,
          })}
        </p>
      </section>
      {confirm.error ? <FailureNotice error={confirm.error} onRetry={run} /> : null}
      <div className="form-actions">
        <button type="button" className="button" onClick={onBack} disabled={confirm.isPending}>
          {t('import.back')}
        </button>
        <button type="button" className="button button--primary" onClick={() => setOpen(true)} disabled={confirm.isPending}>
          {confirm.isPending ? t('import.confirm.running') : t('import.confirm.submit')}
        </button>
      </div>
      {open ? (
        <ConfirmDialog
          title={t('import.confirm.dialogTitle')}
          description={t('import.confirm.dialogBody', { risks: preview.riskCount, actions: preview.actionCount })}
          confirmLabel={t('import.confirm.submit')}
          pending={confirm.isPending}
          onConfirm={run}
          onCancel={() => setOpen(false)}
        />
      ) : null}
    </div>
  );
}

/** UX-A31: atomisk import – ved fejl er intet oprettet. */
function FailureNotice({ error, onRetry }: { error: unknown; onRetry(): void }) {
  const { t } = useTranslation();
  const { unit } = useOutletContext<UnitOutletContext>();
  const conflict = error instanceof ApiProblemError && error.kind === 'conflict';
  return (
    <div className="notice notice--error" role="alert">
      <p>
        <strong>{t('import.failure.title')}</strong>
      </p>
      <p>{conflict ? t('import.failure.conflict') : mutationMessage(error, t)}</p>
      <div className="notice__actions">
        {conflict ? (
          <Link className="button" to={`/u/${unit.id}/imports/new`}>
            {t('import.startOver')}
          </Link>
        ) : (
          <button type="button" className="button" onClick={onRetry}>
            {t('import.retry')}
          </button>
        )}
      </div>
    </div>
  );
}

function RetryNotice({ error, onRetry }: { error: unknown; onRetry(): void }) {
  const { t } = useTranslation();
  const retryable = !(error instanceof ApiProblemError) || ['server', 'network', 'rateLimited'].includes(error.kind);
  return (
    <div className="notice notice--error" role="alert">
      <p>{mutationMessage(error, t)}</p>
      {retryable ? (
        <div className="notice__actions">
          <button type="button" className="button" onClick={onRetry}>
            {t('import.retry')}
          </button>
        </div>
      ) : null}
    </div>
  );
}

function ResultPanel({ result }: { result: ImportResult }) {
  const { t } = useTranslation();
  const { unit } = useOutletContext<UnitOutletContext>();
  return (
    <section className="card import-result" aria-labelledby="import-result" role="status">
      <h2 id="import-result">{t('import.result.title')}</h2>
      <dl className="import-summary">
        <div className="import-summary__item">
          <dt>{t('import.result.batch')}</dt>
          <dd className="import-result__batch">{result.batchId}</dd>
        </div>
        <div className="import-summary__item">
          <dt>{t('import.result.risks')}</dt>
          <dd>{result.createdRiskCount}</dd>
        </div>
        <div className="import-summary__item">
          <dt>{t('import.result.actions')}</dt>
          <dd>{result.createdActionCount}</dd>
        </div>
        <div className="import-summary__item">
          <dt>{t('import.result.drafts')}</dt>
          <dd>{result.draftCount}</dd>
        </div>
      </dl>
      <div className="form-actions">
        <Link className="button button--primary" to={`/u/${unit.id}/risks`}>
          {t('import.result.register')}
        </Link>
        <Link className="button" to={`/u/${unit.id}/imports/new`}>
          {t('import.result.another')}
        </Link>
      </div>
    </section>
  );
}
