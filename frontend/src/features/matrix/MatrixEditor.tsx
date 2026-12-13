import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Modal } from '../../components/Modal';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { mutationMessage } from '../../components/formHelpers';
import { LEVELS, type MatrixLevel, type MatrixVersion, type RiskColor } from './api';
import { cellAt, levelAt, useLevelLabel, type MatrixData } from './helpers';
import { MatrixGrid } from './MatrixGrid';

type Axis = 'probabilityLevels' | 'impactLevels';
type LevelField = 'labelDa' | 'labelEn' | 'descriptionDa' | 'descriptionEn';
/** Redigerbare dele; opsætningsguiden (UX-022 trin 2–4) viser én ad gangen. */
export type MatrixSection = 'colors' | Axis;
const ALL_SECTIONS: readonly MatrixSection[] = ['colors', 'probabilityLevels', 'impactLevels'];

interface MatrixEditorProps {
  source: MatrixVersion;
  pending: boolean;
  error: unknown;
  onPublish(draft: MatrixData): void;
  onCancel(): void;
  sections?: readonly MatrixSection[];
  /** 3, når editoren ligger under et H2-trin i opsætningsguiden (05 §12: ingen niveauspring). */
  headingLevel?: 2 | 3;
}

function clone(matrix: MatrixData): MatrixData {
  return {
    probabilityLevels: matrix.probabilityLevels.map((l) => ({ ...l })),
    impactLevels: matrix.impactLevels.map((l) => ({ ...l })),
    cells: matrix.cells.map((c) => ({ ...c })),
  };
}

/**
 * Matrixeditor (UX-021, UX-022 trin 2–4): niveau-labels og beskrivelser, farve pr. celle,
 * gennemsyn af ændringer og publicering som ny version. Kun tastatur – ingen drag-and-drop.
 */
export function MatrixEditor({ source, pending, error, onPublish, onCancel, sections = ALL_SECTIONS, headingLevel = 2 }: MatrixEditorProps) {
  const Heading = headingLevel === 3 ? 'h3' : 'h2';
  const { t } = useTranslation();
  const label = useLevelLabel();
  const [draft, setDraft] = useState<MatrixData>(() => clone(source));
  const [reviewing, setReviewing] = useState(false);

  const changedCells = useMemo(
    () =>
      draft.cells.filter((cell) => cellAt(source.cells, cell.probability, cell.impact)?.color !== cell.color),
    [draft, source],
  );
  const changedLevels = useMemo(() => {
    const count = (axis: Axis) =>
      draft[axis].filter((level) => {
        const before = levelAt(source[axis], level.value);
        return (
          !before ||
          (['labelDa', 'labelEn', 'descriptionDa', 'descriptionEn'] as const).some(
            (f) => (before[f] ?? '') !== (level[f] ?? ''),
          )
        );
      }).length;
    return count('probabilityLevels') + count('impactLevels');
  }, [draft, source]);
  const blankLabels = [...draft.probabilityLevels, ...draft.impactLevels].some(
    (l) => !l.labelDa.trim() || !l.labelEn.trim(),
  );
  const dirty = changedCells.length > 0 || changedLevels > 0;

  function setColor(probability: number, impact: number, color: RiskColor) {
    setDraft((d) => ({
      ...d,
      cells: d.cells.map((c) => (c.probability === probability && c.impact === impact ? { ...c, color } : c)),
    }));
  }

  function setLevel(axis: Axis, value: number, field: LevelField, text: string) {
    setDraft((d) => ({
      ...d,
      [axis]: d[axis].map((l: MatrixLevel) => (l.value === value ? { ...l, [field]: text } : l)),
    }));
  }

  return (
    <div className="matrix-editor">
      <UnsavedChangesGuard when={dirty && !pending} />
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(error, t)}</p>
        </div>
      ) : null}
      {sections.includes('colors') ? (
        <section className="panel" aria-labelledby="matrix-colors-title">
          <div className="panel__header">
            <Heading id="matrix-colors-title" className="panel__title">
              {t('matrix.editor.colors')}
            </Heading>
          </div>
          <p className="panel__help">{t('matrix.editor.colorsHelp')}</p>
          <MatrixGrid matrix={draft} caption={t('matrix.editor.colors')} onColorChange={setColor} />
        </section>
      ) : null}
      {(['probabilityLevels', 'impactLevels'] as const)
        .filter((axis) => sections.includes(axis))
        .map((axis) => (
          <LevelEditor key={axis} axis={axis} levels={draft[axis]} onChange={setLevel} heading={Heading} />
        ))}
      <section className="panel" aria-labelledby="matrix-review-title">
        <div className="panel__header">
          <Heading id="matrix-review-title" className="panel__title">
            {t('matrix.editor.review')}
          </Heading>
        </div>
        <p>{t('matrix.editor.summary', { cells: changedCells.length, levels: changedLevels })}</p>
        {changedCells.length > 0 ? (
          <ul className="change-list">
            {changedCells.map((cell) => {
              const before = cellAt(source.cells, cell.probability, cell.impact);
              return (
                <li key={`${cell.probability}-${cell.impact}`}>
                  {t('matrix.editor.cellChange', {
                    probability: label(levelAt(draft.probabilityLevels, cell.probability)),
                    impact: label(levelAt(draft.impactLevels, cell.impact)),
                    before: before ? t(`matrix.zone.${before.color}`) : '–',
                    after: t(`matrix.zone.${cell.color}`),
                  })}
                </li>
              );
            })}
          </ul>
        ) : null}
        {blankLabels ? (
          <p className="field__error" role="alert">
            {t('matrix.editor.blankLabels')}
          </p>
        ) : null}
        <div className="form-actions">
          <button type="button" className="button" onClick={onCancel}>
            {t('common.cancel')}
          </button>
          <button
            type="button"
            className="button button--primary"
            disabled={blankLabels || pending}
            onClick={() => setReviewing(true)}
          >
            {t('matrix.publish.action')}
          </button>
        </div>
      </section>
      {reviewing ? (
        <PublishMatrixDialog
          pending={pending}
          onConfirm={() => {
            setReviewing(false);
            onPublish(draft);
          }}
          onCancel={() => setReviewing(false)}
        />
      ) : null}
    </div>
  );
}

function LevelEditor({
  axis,
  levels,
  onChange,
  heading: Heading,
}: {
  axis: Axis;
  levels: MatrixLevel[];
  onChange(axis: Axis, value: number, field: LevelField, text: string): void;
  heading: 'h2' | 'h3';
}) {
  const { t } = useTranslation();
  const titleId = `${axis}-title`;
  return (
    <section className="panel" aria-labelledby={titleId}>
      <div className="panel__header">
        <Heading id={titleId} className="panel__title">
          {t(`matrix.editor.${axis}`)}
        </Heading>
      </div>
      <p className="panel__help">{t('matrix.editor.levelsHelp')}</p>
      <div className="level-grid">
        {LEVELS.map((value) => {
          const level = levels.find((l) => l.value === value);
          if (!level) return null;
          return (
            <fieldset key={value} className="fieldset level-grid__item">
              <legend className="field__label">{t('matrix.level', { value })}</legend>
              {(['labelDa', 'labelEn', 'descriptionDa', 'descriptionEn'] as const).map((field) => {
                const id = `${axis}-${value}-${field}`;
                const multiline = field.startsWith('description');
                return (
                  <div className="field" key={field}>
                    <label className="field__label" htmlFor={id}>
                      {t(`matrix.field.${field}`)}
                    </label>
                    {multiline ? (
                      <textarea
                        id={id}
                        className="textarea"
                        rows={2}
                        value={level[field] ?? ''}
                        onChange={(event) => onChange(axis, value, field, event.target.value)}
                      />
                    ) : (
                      <input
                        id={id}
                        className="input"
                        value={level[field] ?? ''}
                        aria-invalid={(level[field] ?? '').trim() ? undefined : true}
                        onChange={(event) => onChange(axis, value, field, event.target.value)}
                      />
                    )}
                  </div>
                );
              })}
            </fieldset>
          );
        })}
      </div>
    </section>
  );
}

/** Publiceringsdialog (05 §7.21): ny version, aktuelle farver genberegnes, P/I og historik bevares. */
export function PublishMatrixDialog({ pending, onConfirm, onCancel }: { pending: boolean; onConfirm(): void; onCancel(): void }) {
  const { t } = useTranslation();
  return (
    <Modal title={t('matrix.publish.title')} onClose={onCancel}>
      <ul className="dialog__list">
        <li>{t('matrix.publish.newVersion')}</li>
        <li>{t('matrix.publish.recalculated')}</li>
        <li>{t('matrix.publish.valuesUnchanged')}</li>
        <li>{t('matrix.publish.historyKept')}</li>
      </ul>
      <div className="form-actions">
        <button type="button" className="button" onClick={onCancel}>
          {t('common.cancel')}
        </button>
        <button type="button" className="button button--primary" disabled={pending} onClick={onConfirm}>
          {t('matrix.publish.confirm')}
        </button>
      </div>
    </Modal>
  );
}
