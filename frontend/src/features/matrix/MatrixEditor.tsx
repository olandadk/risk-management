import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Modal } from '../../components/Modal';
import { mutationMessage } from '../../components/formHelpers';
import { LEVELS, type MatrixLevel, type MatrixVersion, type RiskColor } from './api';
import { cellAt, levelAt, useLevelLabel, type MatrixData } from './helpers';
import { MatrixGrid } from './MatrixGrid';

type Axis = 'probabilityLevels' | 'impactLevels';
type LevelField = 'labelDa' | 'labelEn' | 'descriptionDa' | 'descriptionEn';

interface MatrixEditorProps {
  source: MatrixVersion;
  pending: boolean;
  error: unknown;
  onPublish(draft: MatrixData): void;
  onCancel(): void;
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
export function MatrixEditor({ source, pending, error, onPublish, onCancel }: MatrixEditorProps) {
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
      {error ? (
        <div className="notice notice--error" role="alert">
          <p>{mutationMessage(error, t)}</p>
        </div>
      ) : null}
      <section className="panel" aria-labelledby="matrix-colors-title">
        <div className="panel__header">
          <h2 id="matrix-colors-title" className="panel__title">
            {t('matrix.editor.colors')}
          </h2>
        </div>
        <p className="panel__help">{t('matrix.editor.colorsHelp')}</p>
        <MatrixGrid matrix={draft} caption={t('matrix.editor.colors')} onColorChange={setColor} />
      </section>
      {(['probabilityLevels', 'impactLevels'] as const).map((axis) => (
        <LevelEditor key={axis} axis={axis} levels={draft[axis]} onChange={setLevel} />
      ))}
      <section className="panel" aria-labelledby="matrix-review-title">
        <div className="panel__header">
          <h2 id="matrix-review-title" className="panel__title">
            {t('matrix.editor.review')}
          </h2>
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
}: {
  axis: Axis;
  levels: MatrixLevel[];
  onChange(axis: Axis, value: number, field: LevelField, text: string): void;
}) {
  const { t } = useTranslation();
  const titleId = `${axis}-title`;
  return (
    <section className="panel" aria-labelledby={titleId}>
      <div className="panel__header">
        <h2 id={titleId} className="panel__title">
          {t(`matrix.editor.${axis}`)}
        </h2>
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
