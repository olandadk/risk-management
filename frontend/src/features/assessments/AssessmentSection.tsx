import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { useFeedback } from '../../components/feedback';
import { isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { ConflictNotice } from '../../components/MutationError';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { useUnitMatrix, type MatrixVersion } from '../matrix/api';
import type { RiskDetail } from '../risks/api';
import { useFormatDate } from '../risks/helpers';
import {
  useAssessmentDraft,
  useCurrentAssessment,
  useDeleteAssessmentDraft,
  useSaveAssessment,
  useUpsertAssessmentDraft,
  type Assessment,
  type AssessmentDraft,
} from './api';
import { initialValues, RATING_KINDS, toPartial, validateRatings, type Errors, type RatingDraft, type RatingKind, type Values } from './helpers';
import { RatingCard, RatingEditor } from './RatingCard';

/** UX-009: aktuel vurdering for ejerenheden og ny, uforanderlig vurderingsversion. */
export function AssessmentSection({ risk, editable }: { risk: RiskDetail; editable: boolean }) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const unit = risk.ownerUnit;
  const current = useCurrentAssessment(tenantId, risk.id, unit.unitType, unit.id);
  const matrix = useUnitMatrix(tenantId, unit.unitType, unit.id);
  const draft = useAssessmentDraft(editable ? tenantId : '', risk.id, unit.id);
  const [editing, setEditing] = useState(false);

  if (current.isPending || current.error) return <QueryState query={current} />;
  const latest = current.data ?? null;

  return (
    <>
      <section className="panel" aria-labelledby="current-assessment-title">
        <div className="panel__header">
          <h2 id="current-assessment-title" className="panel__title">
            {t('assessment.current')}
          </h2>
          {editable && !editing ? (
            <button
              type="button"
              className="button button--primary"
              disabled={!matrix.data || draft.isPending}
              onClick={() => setEditing(true)}
            >
              {draft.data ? t('assessment.continueDraft') : t('assessment.new')}
            </button>
          ) : null}
        </div>
        {latest ? (
          <>
            <p className="panel__help">
              {t('assessment.meta', {
                version: latest.versionNumber,
                date: formatDate(latest.savedAt, true),
                user: latest.savedBy.displayName,
                unit: latest.assessmentUnit.name,
              })}{' '}
              {matrix.data && matrix.data.id === latest.matrixVersionId
                ? t('assessment.matrixCurrent', { number: matrix.data.versionNumber })
                : t('assessment.matrixOlder')}
            </p>
            <div className="card-list rating-cards">
              {RATING_KINDS.map((kind) => (
                <RatingCard key={kind} kind={kind} rating={latest[kind]} />
              ))}
            </div>
          </>
        ) : (
          <p className="panel__help">{t('assessment.none')}</p>
        )}
      </section>
      {editing && matrix.data && !draft.isPending ? (
        <AssessmentForm
          risk={risk}
          matrix={matrix.data}
          draft={draft.data ?? null}
          current={latest}
          onDone={() => setEditing(false)}
        />
      ) : null}
    </>
  );
}

interface FormProps {
  risk: RiskDetail;
  matrix: MatrixVersion;
  draft: AssessmentDraft | null;
  current: Assessment | null;
  onDone(): void;
}

function AssessmentForm({ risk, matrix, draft, current, onDone }: FormProps) {
  const { t } = useTranslation();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const unit = risk.ownerUnit;
  const save = useSaveAssessment(tenantId, risk.id);
  const upsert = useUpsertAssessmentDraft(tenantId, risk.id);
  const remove = useDeleteAssessmentDraft(tenantId, risk.id);
  const { key, renew } = useIdempotencyKey();
  const [start] = useState(() => initialValues(draft, current));
  const [values, setValues] = useState<Values>(start.values);
  const [withTarget, setWithTarget] = useState(start.target);
  const [errors, setErrors] = useState<Errors>({});
  const draftConflict = isPreconditionFailed(upsert.error) || isPreconditionFailed(remove.error);
  const serverIssues = Object.values(fieldErrors(save.error));

  function change(kind: RatingKind, value: RatingDraft) {
    setValues((v) => ({ ...v, [kind]: value }));
  }

  async function saveDraft() {
    try {
      await upsert.mutateAsync({
        version: draft?.version ?? null,
        body: {
          unitId: unit.id,
          matrixVersionId: matrix.id,
          inherent: toPartial(values.inherent),
          residual: toPartial(values.residual),
          target: withTarget ? toPartial(values.target) : null,
        },
      });
      notify(t('assessment.draftSaved'));
    } catch {
      // Vises nedenfor.
    }
  }

  async function discardDraft() {
    if (!draft) {
      onDone();
      return;
    }
    try {
      await remove.mutateAsync({ draft });
      notify(t('assessment.draftDiscarded'));
      onDone();
    } catch {
      // Vises nedenfor.
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const next = validateRatings(values, withTarget, t('form.validation.required'));
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    const rating = (r: RatingDraft) => ({
      probability: r.probability ?? 0,
      impact: r.impact ?? 0,
      rationale: r.rationale.trim(),
    });
    try {
      await save.mutateAsync({
        idempotencyKey: key,
        body: {
          assessmentUnitType: unit.unitType,
          assessmentUnitId: unit.id,
          inherent: rating(values.inherent),
          residual: rating(values.residual),
          target: withTarget ? rating(values.target) : null,
          targetActionIds: [],
        },
      });
      renew();
      notify(t('assessment.saved'));
      // Klienten kasserer kladden efter en gemt vurdering (F6-12); fejl her er ikke kritisk.
      if (draft) await remove.mutateAsync({ draft }).catch(() => undefined);
      onDone();
    } catch {
      // Vises nedenfor.
    }
  }

  const draftStale = draft !== null && draft.matrixVersionId !== matrix.id;

  return (
    <form className="form" onSubmit={submit} noValidate aria-labelledby="new-assessment-title">
      <div className="panel__header">
        <h2 id="new-assessment-title" className="panel__title">
          {t('assessment.newTitle')}
        </h2>
      </div>
      <div className="notice" role="note">
        <p>{t('assessment.immutableNotice')}</p>
      </div>
      {draftStale ? (
        <div className="notice" role="status">
          <p>{t('assessment.draftStaleMatrix')}</p>
        </div>
      ) : null}
      {draftConflict ? <ConflictNotice onReload={onDone} /> : null}
      {RATING_KINDS.filter((k) => k !== 'target').map((kind) => (
        <RatingEditor key={kind} kind={kind} value={values[kind]} matrix={matrix} errors={errors[kind] ?? {}} onChange={(v) => change(kind, v)} />
      ))}
      <label className="choice">
        <input type="checkbox" checked={withTarget} onChange={(e) => setWithTarget(e.target.checked)} /> {t('assessment.addTarget')}
      </label>
      {withTarget ? (
        <>
          <RatingEditor
            kind="target"
            value={values.target}
            matrix={matrix}
            errors={errors.target ?? {}}
            onChange={(v) => change('target', v)}
          />
          {/* Target kræver mindst én planlagt handling (F6-13); handlinger leveres i Fase 7. */}
          <div className="notice" role="note">
            <p>{t('assessment.targetNeedsActions')}</p>
          </div>
        </>
      ) : null}
      {save.error ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(save.error, t, 'assessment.noMatrix')}</p>
          {serverIssues.length > 0 ? (
            <ul>
              {serverIssues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {(upsert.error || remove.error) && !draftConflict ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(upsert.error ?? remove.error, t)}</p>
        </div>
      ) : null}
      <div className="form-actions">
        <button type="button" className="button" disabled={remove.isPending} onClick={() => void discardDraft()}>
          {draft ? t('assessment.discardDraft') : t('common.cancel')}
        </button>
        <button type="button" className="button" disabled={upsert.isPending} onClick={() => void saveDraft()}>
          {t('assessment.saveDraft')}
        </button>
        <button type="submit" className="button button--primary" disabled={save.isPending || withTarget}>
          {t('assessment.save')}
        </button>
      </div>
    </form>
  );
}
