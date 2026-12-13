import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { fieldErrors, useIdempotencyKey } from '../../api/forms';
import { useFeedback } from '../../components/feedback';
import { isPreconditionFailed, mutationMessage } from '../../components/formHelpers';
import { ConflictNotice } from '../../components/MutationError';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { targetCandidates, useActions } from '../actions/api';
import { useUnitMatrix, type MatrixVersion } from '../matrix/api';
import type { RiskDetail, UnitRef } from '../risks/api';
import { useFormatDate } from '../risks/helpers';
import {
  useAssessmentDraft,
  useDeleteAssessmentDraft,
  useSaveAssessment,
  useUnitAssessment,
  useUpsertAssessmentDraft,
  type Assessment,
  type AssessmentDraft,
} from './api';
import { initialValues, RATING_KINDS, toPartial, validateRatings, type Errors, type RatingDraft, type RatingKind, type Values } from './helpers';
import { RatingCard, RatingEditor } from './RatingCard';

/**
 * UX-009: aktuel vurdering og ny, uforanderlig vurderingsversion for vurderingsenheden.
 * Ejerkontekst vurderer for ejerenheden. Tilknyttet kontekst (F7-08, LNK-010) viser ejerens
 * fælles vurdering read-only og enhedens egen lokale vurdering, som aldrig kopieres fra ejeren.
 */
export function AssessmentSection({ risk, editable, contextUnit }: { risk: RiskDetail; editable: boolean; contextUnit: UnitRef }) {
  const linked = contextUnit.id !== risk.ownerUnit.id && risk.linkedUnits.some((l) => l.unit.id === contextUnit.id);
  if (!linked) return <UnitAssessment risk={risk} unit={risk.ownerUnit} linked={false} editable={editable} />;
  return (
    <>
      <OwnerAssessment risk={risk} />
      <UnitAssessment risk={risk} unit={contextUnit} linked editable={!risk.isDeleted} />
    </>
  );
}

/** Ejerens fælles vurdering vist til orientering i tilknyttet kontekst (UX-006). */
function OwnerAssessment({ risk }: { risk: RiskDetail }) {
  const { t } = useTranslation();
  return (
    <section className="panel" aria-labelledby="owner-assessment-title">
      <div className="panel__header">
        <h2 id="owner-assessment-title" className="panel__title">
          {t('assessment.ownerCommon')}
        </h2>
      </div>
      <p className="panel__help">
        {risk.ownerUnit.name} · {t('assessment.ownerCommonHelp')}
      </p>
      <div className="card-list rating-cards">
        {RATING_KINDS.map((kind) => (
          <RatingCard key={kind} kind={kind} rating={risk[kind]} />
        ))}
      </div>
    </section>
  );
}

interface UnitAssessmentProps {
  risk: RiskDetail;
  unit: UnitRef;
  linked: boolean;
  editable: boolean;
}

function UnitAssessment({ risk, unit, linked, editable }: UnitAssessmentProps) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const current = useUnitAssessment(tenantId, risk.id, { unitType: unit.unitType, unitId: unit.id, linked });
  const matrix = useUnitMatrix(tenantId, unit.unitType, unit.id);
  const draft = useAssessmentDraft(editable ? tenantId : '', risk.id, unit.id);
  const [editing, setEditing] = useState(false);

  if (current.isPending || current.error) return <QueryState query={current} />;
  const latest = current.data ?? null;
  const titleId = linked ? 'local-assessment-title' : 'current-assessment-title';

  return (
    <>
      <section className="panel" aria-labelledby={titleId}>
        <div className="panel__header">
          <h2 id={titleId} className="panel__title">
            {linked ? t('assessment.localTitle', { unit: unit.name }) : t('assessment.current')}
          </h2>
          {editable && !editing ? (
            <button
              type="button"
              className="button button--primary"
              disabled={!matrix.data || draft.isPending}
              onClick={() => setEditing(true)}
            >
              {draft.data
                ? t('assessment.continueDraft')
                : linked
                  ? t(latest ? 'risk.action.updateLocalAssessment' : 'risk.action.createLocalAssessment')
                  : t('assessment.new')}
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
          <p className="panel__help">{linked ? t('assessment.notAssessedLocal', { unit: unit.name }) : t('assessment.none')}</p>
        )}
      </section>
      {editing && matrix.data && !draft.isPending ? (
        <AssessmentForm
          risk={risk}
          unit={unit}
          linked={linked}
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
  unit: UnitRef;
  linked: boolean;
  matrix: MatrixVersion;
  draft: AssessmentDraft | null;
  current: Assessment | null;
  onDone(): void;
}

function AssessmentForm({ risk, unit, linked, matrix, draft, current, onDone }: FormProps) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { notify } = useFeedback();
  const { activeTenant } = useSession();
  const tenantId = activeTenant?.id ?? '';
  const save = useSaveAssessment(tenantId, risk.id, linked);
  const actions = useActions(tenantId, risk.id);
  const candidates = targetCandidates(actions.data ?? [], unit.id);
  const upsert = useUpsertAssessmentDraft(tenantId, risk.id);
  const remove = useDeleteAssessmentDraft(tenantId, risk.id);
  const { key, renew } = useIdempotencyKey();
  const [start] = useState(() => initialValues(draft, current));
  const [values, setValues] = useState<Values>(start.values);
  const [withTarget, setWithTarget] = useState(start.target);
  const [targetActionIds, setTargetActionIds] = useState<string[]>(() =>
    current?.target ? (current.targetActionIds ?? []) : [],
  );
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
          // Kun handlinger, der stadig tilbydes (en aflyst handling falder ud af listen).
          targetActionIds: withTarget ? selectedTargets : [],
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
  const selectedTargets = targetActionIds.filter((id) => candidates.some((a) => a.id === id));
  const targetBlocked = withTarget && selectedTargets.length === 0;

  function toggleTargetAction(actionId: string, checked: boolean) {
    setTargetActionIds((ids) => (checked ? [...ids, actionId] : ids.filter((id) => id !== actionId)));
  }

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
          {/* Target kræver mindst én planlagt handling (F6-13, F7-12; ophæver F6-18). */}
          <fieldset className="fieldset" aria-describedby="target-actions-help">
            <legend className="field__label">{t('assessment.targetActions')}</legend>
            <p id="target-actions-help" className="field__help">
              {t('assessment.targetNeedsActions')}
            </p>
            {actions.isPending ? (
              <QueryState query={actions} lines={2} />
            ) : candidates.length === 0 ? (
              <p className="panel__help">{t('assessment.noActionsForTarget')}</p>
            ) : (
              <ul className="choice-list">
                {candidates.map((action) => (
                  <li key={action.id}>
                    <label className="choice">
                      <input
                        type="checkbox"
                        checked={targetActionIds.includes(action.id)}
                        onChange={(e) => toggleTargetAction(action.id, e.target.checked)}
                      />{' '}
                      {action.description}{' '}
                      <span className="table__secondary">
                        · {t(`action.status.${action.status}`)} · {formatDate(action.deadline)}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
          </fieldset>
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
        <button type="submit" className="button button--primary" disabled={save.isPending || targetBlocked}>
          {t('assessment.save')}
        </button>
      </div>
    </form>
  );
}
