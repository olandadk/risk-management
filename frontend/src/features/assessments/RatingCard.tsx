import { useTranslation } from 'react-i18next';
import { Field } from '../../components/Field';
import { describedBy } from '../../components/formHelpers';
import type { MatrixVersion } from '../matrix/api';
import { LEVELS } from '../matrix/api';
import { cellAt, levelAt, useLevelLabel } from '../matrix/helpers';
import type { Rating } from '../risks/api';
import { ZoneBadge } from '../risks/RiskBadges';
import type { RatingDraft, RatingKind } from './helpers';


/**
 * Visning af én gemt vurdering (UX-009 kort): P, I, score, farvezone og begrundelse. Historisk
 * visning bruger den gemte farve; aktuel farve vises kun supplerende og mærket (UX-013, MAT-023).
 */
export function RatingCard({ kind, rating, historic = false }: { kind: RatingKind; rating: Rating | null | undefined; historic?: boolean }) {
  const { t } = useTranslation();
  return (
    <article className="card rating-card" aria-label={t(`assessment.kind.${kind}`)}>
      <h3 className="card__title">{t(`assessment.kind.${kind}`)}</h3>
      {rating ? (
        <>
          <p className="card__meta">
            {t('assessment.pi', { probability: rating.probability, impact: rating.impact })} · {t('matrix.score')}{' '}
            <strong>{rating.score}</strong>
          </p>
          <div className="card__badges">
            <ZoneBadge color={historic ? rating.savedColor : rating.currentColor} label={historic ? t('assessment.savedZone') : undefined} />
            {historic && rating.currentColor !== rating.savedColor ? (
              <ZoneBadge color={rating.currentColor} label={t('assessment.currentAppetite')} />
            ) : null}
          </div>
          <p className="rating-card__rationale">{rating.rationale}</p>
        </>
      ) : (
        <p className="card__meta">{t('assessment.notSet')}</p>
      )}
    </article>
  );
}

interface RatingEditorProps {
  kind: RatingKind;
  value: RatingDraft;
  matrix: MatrixVersion;
  errors: Partial<Record<'probability' | 'impact' | 'rationale', string>>;
  onChange(value: RatingDraft): void;
}

/**
 * Redigering af én type (UX-009): P/I som radiogrupper 1–5 med konfigurerede labels, live score
 * P×I og farvezone slået op i den gældende matrixcelle (UX-A14) – aldrig scoreintervaller.
 */
export function RatingEditor({ kind, value, matrix, errors, onChange }: RatingEditorProps) {
  const { t, i18n } = useTranslation();
  const label = useLevelLabel();
  const english = i18n.language.startsWith('en');
  const score = value.probability !== null && value.impact !== null ? value.probability * value.impact : null;
  const cell = value.probability !== null && value.impact !== null ? cellAt(matrix.cells, value.probability, value.impact) : undefined;
  const prefix = `asm-${kind}`;

  function axis(axisKey: 'probability' | 'impact') {
    const levels = axisKey === 'probability' ? matrix.probabilityLevels : matrix.impactLevels;
    const error = errors[axisKey];
    return (
      <fieldset className="fieldset" id={`${prefix}-${axisKey}`} {...describedBy(`${prefix}-${axisKey}`, { error })}>
        <legend className="field__label">
          {t(`matrix.axis.${axisKey}`)}{' '}
          <span className="field__required" aria-hidden="true">
            *
          </span>
        </legend>
        <div className="segmented">
          {LEVELS.map((level) => {
            const meta = levelAt(levels, level);
            const description = english ? meta?.descriptionEn : meta?.descriptionDa;
            return (
              <label key={level} className="segmented__option" title={description ?? undefined}>
                <input
                  type="radio"
                  name={`${prefix}-${axisKey}`}
                  value={level}
                  checked={value[axisKey] === level}
                  onChange={() => onChange({ ...value, [axisKey]: level })}
                />
                <span>
                  {level} {label(meta)}
                </span>
              </label>
            );
          })}
        </div>
        {error ? (
          <span id={`${prefix}-${axisKey}-error`} className="field__error">
            {error}
          </span>
        ) : null}
      </fieldset>
    );
  }

  return (
    <section className="panel rating-editor" aria-labelledby={`${prefix}-title`}>
      <h3 id={`${prefix}-title`} className="panel__title">
        {t(`assessment.kind.${kind}`)}
      </h3>
      {axis('probability')}
      {axis('impact')}
      <p className="rating-editor__result" aria-live="polite">
        {t('matrix.score')}: <strong>{score ?? '–'}</strong>{' '}
        {cell ? <ZoneBadge color={cell.color} /> : <span className="table__secondary">{t('assessment.chooseBoth')}</span>}
      </p>
      <Field id={`${prefix}-rationale`} label={t('assessment.rationale')} required error={errors.rationale}>
        <textarea
          id={`${prefix}-rationale`}
          className="textarea"
          value={value.rationale}
          onChange={(e) => onChange({ ...value, rationale: e.target.value })}
          {...describedBy(`${prefix}-rationale`, { error: errors.rationale })}
        />
      </Field>
    </section>
  );
}
