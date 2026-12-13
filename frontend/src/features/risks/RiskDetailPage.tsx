import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink, useLocation, useNavigate, useOutletContext, useParams } from 'react-router';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { Badge } from '../../components/Badge';
import { Field } from '../../components/Field';
import { useFeedback } from '../../components/feedback';
import { FormErrorSummary } from '../../components/FormErrorSummary';
import { describedBy, isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { ConflictNotice } from '../../components/MutationError';
import { NotFoundState } from '../../components/NotFoundState';
import { PageHeader } from '../../components/PageHeader';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { AssessmentHistory } from '../assessments/AssessmentHistory';
import { RiskAuditTrail } from '../audit/RiskAuditTrail';
import { AssessmentSection } from '../assessments/AssessmentSection';
import { ActionsSection } from '../actions/ActionsSection';
import { useCatalog } from '../catalogs/api';
import { DocumentsSection } from '../followup/DocumentsSection';
import { FollowUpLog, FollowUpSection } from '../followup/FollowUpSection';
import { useUnitMembers } from '../members/api';
import type { UnitOutletContext } from '../units/UnitLayout';
import { useRisk, useRiskLifecycle, useUpdateRisk, type RiskDetail } from './api';
import { activationChecklist, diffForUpdate, formFromRisk, useFormatDate, validateForm, type RiskFormValues } from './helpers';
import { StatusBadge } from './RiskBadges';
import { CloseDialog, ReopenDialog, RestoreDialog, StatusDialog, TrashDialog } from './RiskDialogs';
import { LinkedUnitsPanel, TransferDialog } from './RiskOwnershipPanels';

/** Sektioner i UX-008 (deep-link via URL). */
const SECTIONS = ['overview', 'assessment', 'actions', 'followup', 'documents', 'history'] as const;
type Section = (typeof SECTIONS)[number];

type Dialog = 'status' | 'close' | 'reopen' | 'trash' | 'restore' | 'transfer' | null;

function isSection(value: string | undefined): value is Section {
  return (SECTIONS as readonly string[]).includes(value ?? '');
}

/** `/u/:unitId/risks/:riskUuid/:section?` (UX-008/UX-009/UX-013). */
export function RiskDetailPage() {
  const { riskUuid, section } = useParams();
  const { activeTenant } = useSession();
  const risk = useRisk(activeTenant?.id ?? '', riskUuid);
  if (section !== undefined && !isSection(section)) return <NotFoundState />;
  if (!risk.data) return <QueryState query={risk} />;
  return <RiskDetailView key={risk.data.id} risk={risk.data} section={section ?? 'overview'} />;
}

function RiskDetailView({ risk, section }: { risk: RiskDetail; section: Section }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const { unit } = useOutletContext<UnitOutletContext>();
  const [dialog, setDialog] = useState<Dialog>(null);
  // F7-16: ejer- eller tilknyttet kontekst bestemmes af enheden i URL'en.
  const owned = risk.ownerUnit.id === unit.id;
  const contextUnit = { id: unit.id, unitType: unit.unitType, code: unit.code, name: unit.name };
  // Kun ejerkonteksten redigerer fælles risikodata (UX-A07); slettede risici er låste (DEL-002).
  const editable = owned && !risk.isDeleted;
  const base = `/u/${unit.id}/risks/${risk.id}`;
  const createdCode = (location.state as { createdCode?: string } | null)?.createdCode;

  return (
    <>
      <PageHeader
        title={`${risk.riskCode} · ${risk.title}`}
        breadcrumb={[activeTenant?.name, unit.name, <Link key="register" to={`/u/${unit.id}/risks`}>{t('risk.register.title')}</Link>]}
        actions={
          editable ? (
            <RiskActions risk={risk} onOpen={setDialog} />
          ) : risk.isDeleted && owned ? (
            <button type="button" className="button button--primary" onClick={() => setDialog('restore')}>
              {t('risk.action.restore')}
            </button>
          ) : null
        }
      />
      <div className="card__badges unit-meta">
        <StatusBadge status={risk.status} />
        <Badge tone="strong">
          {owned ? t('risk.ownedBy', { unit: risk.ownerUnit.name }) : t('risk.linkedFrom', { unit: risk.ownerUnit.name })}
        </Badge>
        {risk.isDeleted ? <Badge tone="muted">{t('risk.inTrash')}</Badge> : null}
        <span className="table__secondary">{t('risk.updatedAt', { date: formatDate(risk.updatedAt, true) })}</span>
      </div>
      {risk.isDeleted ? (
        <div className="notice notice--error" role="status">
          <p>{t('risk.deletedBanner', { date: formatDate(risk.deletedAt, true) })}</p>
        </div>
      ) : risk.isDraft ? (
        <div className="notice" role="status">
          <p>{createdCode ? t('risk.createdBanner', { code: createdCode }) : null} {t('risk.draftBanner')}</p>
        </div>
      ) : null}
      {risk.status === 'CLOSED' && risk.closureReason ? (
        <div className="notice" role="status">
          <p>{t('risk.closedBanner', { date: formatDate(risk.closedAt), reason: risk.closureReason })}</p>
        </div>
      ) : null}
      {!owned ? (
        <div className="notice" role="note">
          <p>{t('risk.linkedContext', { unit: risk.ownerUnit.name })}</p>
        </div>
      ) : null}

      <nav className="tabs" aria-label={t('risk.sections')}>
        {SECTIONS.map((key) => (
          <NavLink
            key={key}
            end
            to={key === 'overview' ? base : `${base}/${key}`}
            className={({ isActive }) => (isActive ? 'tabs__tab tabs__tab--active' : 'tabs__tab')}
          >
            {t(`risk.section.${key}`)}
          </NavLink>
        ))}
      </nav>

      {section === 'overview' ? (
        <>
          {risk.isDraft && editable ? <ActivationPanel risk={risk} /> : null}
          <OverviewForm risk={risk} editable={editable} />
          <LinkedUnitsPanel risk={risk} editable={editable} />
        </>
      ) : section === 'assessment' ? (
        <AssessmentSection risk={risk} editable={editable} contextUnit={contextUnit} />
      ) : section === 'actions' ? (
        <ActionsSection risk={risk} contextUnit={contextUnit} />
      ) : section === 'followup' ? (
        <FollowUpSection risk={risk} writable={editable} />
      ) : section === 'documents' ? (
        <DocumentsSection risk={risk} writable={editable} />
      ) : (
        <>
          <AssessmentHistory risk={risk} />
          {/* UX-013 visning 2 (F7-15): opfølgningsloggen read-only. */}
          <section className="panel" aria-labelledby="history-followup-title">
            <div className="panel__header">
              <h2 id="history-followup-title" className="panel__title">
                {t('followUp.title')}
              </h2>
            </div>
            <FollowUpLog risk={risk} />
          </section>
          {/* UX-013 visning 3 (F8-10): kun virksomhedsadministrator. */}
          <RiskAuditTrail riskId={risk.id} />
        </>
      )}

      {dialog === 'status' ? <StatusDialog risk={risk} onClose={() => setDialog(null)} /> : null}
      {dialog === 'close' ? <CloseDialog risk={risk} onClose={() => setDialog(null)} /> : null}
      {dialog === 'reopen' ? <ReopenDialog risk={risk} onClose={() => setDialog(null)} /> : null}
      {dialog === 'trash' ? (
        <TrashDialog risk={risk} onClose={() => setDialog(null)} onDone={() => navigate(`/u/${unit.id}/risks`)} />
      ) : null}
      {dialog === 'restore' ? <RestoreDialog risk={risk} onClose={() => setDialog(null)} onDone={() => undefined} /> : null}
      {dialog === 'transfer' ? (
        <TransferDialog
          risk={risk}
          onClose={() => setDialog(null)}
          onDone={(next) => navigate(`/u/${next.id}/risks/${risk.id}`)}
        />
      ) : null}
    </>
  );
}

/** Kontekstafhængige livscyklushandlinger (UX-008 overflow). */
function RiskActions({ risk, onOpen }: { risk: RiskDetail; onOpen(dialog: Dialog): void }) {
  const { t } = useTranslation();
  return (
    <div className="table__actions">
      {risk.status === 'OPEN' || risk.status === 'MITIGATING' || risk.status === 'ACCEPTED' ? (
        <>
          <button type="button" className="button" onClick={() => onOpen('status')}>
            {t('risk.action.changeStatus')}
          </button>
          <button type="button" className="button" onClick={() => onOpen('close')}>
            {t('risk.action.close')}
          </button>
        </>
      ) : null}
      {risk.status === 'CLOSED' ? (
        <button type="button" className="button" onClick={() => onOpen('reopen')}>
          {t('risk.action.reopen')}
        </button>
      ) : null}
      <button type="button" className="button" onClick={() => onOpen('transfer')}>
        {t('risk.action.transfer')}
      </button>
      <button type="button" className="button button--danger" onClick={() => onOpen('trash')}>
        {t('risk.action.trash')}
      </button>
    </div>
  );
}

/** Aktiveringspanel (UX-008): checklist; knappen er deaktiveret, til klientkravene er opfyldt. */
function ActivationPanel({ risk }: { risk: RiskDetail }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const lifecycle = useRiskLifecycle(activeTenant?.id ?? '');
  const { key, renew } = useIdempotencyKey();
  const checklist = activationChecklist(risk);
  const ready = checklist.every((c) => c.done);
  const serverIssues = Object.values(fieldErrors(lifecycle.error));

  async function activate() {
    try {
      await lifecycle.mutateAsync({ risk, command: { kind: 'activate' }, idempotencyKey: key });
      renew();
      notify(t('risk.feedback.activated', { code: risk.riskCode }));
    } catch {
      // Vises i panelet.
    }
  }

  return (
    <section className="panel" aria-labelledby="activation-title">
      <div className="panel__header">
        <h2 id="activation-title" className="panel__title">
          {t('risk.activation.title')}
        </h2>
      </div>
      <ul className="checklist">
        {checklist.map(({ item, done }) => (
          <li key={item} className={done ? 'checklist__item checklist__item--done' : 'checklist__item'}>
            <span aria-hidden="true">{done ? '✓' : '○'}</span> {t(`risk.activation.item.${item}`)}{' '}
            <span className="visually-hidden">{t(done ? 'risk.activation.done' : 'risk.activation.missing')}</span>
          </li>
        ))}
      </ul>
      {lifecycle.error ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(lifecycle.error, t, 'risk.error.transition')}</p>
          {serverIssues.length > 0 ? (
            <ul>
              {serverIssues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      <div className="form-actions">
        <button type="button" className="button button--primary" disabled={!ready || lifecycle.isPending} onClick={() => void activate()}>
          {t('risk.action.activate')}
        </button>
      </div>
    </section>
  );
}

const FIELD_ORDER: (keyof RiskFormValues)[] = [
  'title',
  'objectiveId',
  'categoryId',
  'riskEvent',
  'cause',
  'consequence',
  'ownerUserId',
  'nextReviewDate',
];

/** Overbliksformular (UX-008). Risk Objective, Event, Cause og Consequence er adskilte felter. */
function OverviewForm({ risk, editable }: { risk: RiskDetail; editable: boolean }) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const scope = { type: 'unit' as const, unitType: risk.ownerUnit.unitType, unitId: risk.ownerUnit.id };
  const objectives = useCatalog(tenantId, 'objectives', scope, { enabled: editable });
  const categories = useCatalog(tenantId, 'categories', scope, { enabled: editable });
  const members = useUnitMembers(editable ? tenantId : undefined, risk.ownerUnit.unitType, risk.ownerUnit.id);
  const update = useUpdateRisk(tenantId);
  const [initial, setInitial] = useState(() => formFromRisk(risk));
  const [values, setValues] = useState(initial);
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});
  const [submitCount, setSubmitCount] = useState(0);
  const active = !risk.isDraft && risk.status !== 'CLOSED';
  const conflict = isPreconditionFailed(update.error);

  const labels: Record<keyof RiskFormValues, string> = {
    title: t('risk.field.title'),
    objectiveId: t('risk.field.objective'),
    categoryId: t('risk.field.category'),
    riskEvent: t('risk.field.riskEvent'),
    cause: t('risk.field.cause'),
    consequence: t('risk.field.consequence'),
    ownerUserId: t('risk.field.owner'),
    nextReviewDate: t('risk.field.nextReview'),
  };
  const serverErrors = fieldErrors(update.error);
  const errors = { ...serverErrors, ...clientErrors };
  const dirty = Object.keys(diffForUpdate(initial, values)).length > 0;

  function set(key: keyof RiskFormValues, value: string) {
    setValues((v) => ({ ...v, [key]: value }));
  }

  function reload() {
    // Brugerens tekst bevares i ConflictNotice; formularen nulstilles til seneste version.
    const latest = formFromRisk(risk);
    setInitial(latest);
    setValues(latest);
    update.reset();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const issues = validateForm(values, active);
    const next = Object.fromEntries(Object.keys(issues).map((k) => [k, t('form.validation.required')]));
    setClientErrors(next);
    setSubmitCount((n) => n + 1);
    if (Object.keys(next).length > 0) return;
    const body = diffForUpdate(initial, values);
    if (Object.keys(body).length === 0) return;
    try {
      const saved = await update.mutateAsync({ risk, body });
      const latest = formFromRisk(saved);
      setInitial(latest);
      setValues(latest);
      notify(t('common.saved'));
    } catch {
      setSubmitCount((n) => n + 1);
    }
  }

  const objectiveOptions = (objectives.data ?? []).filter((o) => o.isActive || o.id === values.objectiveId);
  const categoryOptions = (categories.data ?? []).filter((c) => c.isActive || c.id === values.categoryId);
  const memberOptions = (members.data ?? []).filter((m) => (m.isActive && m.user.isActive) || m.user.id === values.ownerUserId);

  if (!editable) return <OverviewReadOnly risk={risk} labels={labels} />;

  const message =
    update.error && !conflict && Object.keys(serverErrors).length === 0 ? mutationMessage(update.error, t) : null;
  const unsaved = conflict
    ? FIELD_ORDER.filter((k) => values[k] !== initial[k])
        .map((k) => `${labels[k]}: ${values[k]}`)
        .join('\n')
    : null;

  function selectProps(key: keyof RiskFormValues) {
    return {
      id: `risk-${key}`,
      className: 'select',
      value: values[key],
      onChange: (e: { target: { value: string } }) => set(key, e.target.value),
      ...describedBy(`risk-${key}`, { error: errors[key] }),
    };
  }

  function textProps(key: keyof RiskFormValues) {
    return {
      id: `risk-${key}`,
      value: values[key],
      onChange: (e: { target: { value: string } }) => set(key, e.target.value),
      ...describedBy(`risk-${key}`, { error: errors[key] }),
    };
  }

  return (
    <form className="form panel" onSubmit={submit} noValidate aria-labelledby="overview-title">
      <UnsavedChangesGuard when={dirty && !update.isPending} />
      <div className="panel__header">
        <h2 id="overview-title" className="panel__title">
          {t('risk.section.overview')}
        </h2>
      </div>
      {conflict ? <ConflictNotice unsaved={unsaved} onReload={reload} /> : null}
      <FormErrorSummary errors={errors} labels={labels} idPrefix="risk" submitCount={submitCount} message={message} />
      <div className="form-grid">
        <Field id="risk-title" label={labels.title} required error={errors.title}>
          <input className="input" maxLength={300} {...textProps('title')} />
        </Field>
        <Field id="risk-objectiveId" label={labels.objectiveId} required={active} error={errors.objectiveId}>
          <select {...selectProps('objectiveId')}>
            <option value="">{t('risk.notSelected')}</option>
            {objectiveOptions.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id="risk-categoryId" label={labels.categoryId} required={active} error={errors.categoryId}>
          <select {...selectProps('categoryId')}>
            <option value="">{t('risk.notSelected')}</option>
            {categoryOptions.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field id="risk-ownerUserId" label={labels.ownerUserId} error={errors.ownerUserId}>
          <select {...selectProps('ownerUserId')}>
            <option value="">{t('risk.notSelected')}</option>
            {memberOptions.map((m) => (
              <option key={m.user.id} value={m.user.id}>
                {m.user.displayName}
              </option>
            ))}
          </select>
        </Field>
        <Field id="risk-nextReviewDate" label={labels.nextReviewDate} error={errors.nextReviewDate}>
          <input className="input" type="date" {...textProps('nextReviewDate')} />
        </Field>
      </div>
      <Field id="risk-riskEvent" label={labels.riskEvent} required help={t('risk.help.riskEvent')} error={errors.riskEvent}>
        <textarea className="textarea" {...textProps('riskEvent')} />
      </Field>
      <Field id="risk-cause" label={labels.cause} required={active} help={t('risk.help.cause')} error={errors.cause}>
        <textarea className="textarea" {...textProps('cause')} />
      </Field>
      <Field id="risk-consequence" label={labels.consequence} required={active} help={t('risk.help.consequence')} error={errors.consequence}>
        <textarea className="textarea" {...textProps('consequence')} />
      </Field>
      <div className="form-actions">
        <button type="button" className="button" disabled={!dirty || update.isPending} onClick={() => setValues(initial)}>
          {t('common.cancel')}
        </button>
        <button type="submit" className="button button--primary" disabled={!dirty || update.isPending}>
          {t('risk.action.saveChanges')}
        </button>
      </div>
    </form>
  );
}

function OverviewReadOnly({ risk, labels }: { risk: RiskDetail; labels: Record<keyof RiskFormValues, string> }) {
  const formatDate = useFormatDate();
  const rows: [string, string][] = [
    [labels.title, risk.title],
    [labels.objectiveId, risk.objective?.name ?? '–'],
    [labels.categoryId, risk.category?.name ?? '–'],
    [labels.riskEvent, risk.riskEvent],
    [labels.cause, risk.cause ?? '–'],
    [labels.consequence, risk.consequence ?? '–'],
    [labels.ownerUserId, risk.owner?.displayName ?? '–'],
    [labels.nextReviewDate, formatDate(risk.nextReviewDate)],
  ];
  return (
    <section className="panel">
      <dl className="detail-list">
        {rows.map(([label, value]) => (
          <div key={label} className="detail-list__row">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
