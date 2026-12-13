import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { LEVELS, RISK_COLORS, type RiskColor } from './api';
import { cellAt, levelAt, useLevelLabel, ZONE_SYMBOL, type MatrixData } from './helpers';

interface MatrixGridProps {
  matrix: MatrixData;
  caption: string;
  /** Redigeringstilstand: farvevalg pr. celle via tastaturbetjent select (05 §7.21). */
  onColorChange?(probability: number, impact: number, color: RiskColor): void;
  /** Ekstra celleindhold, fx Risk ID'er på dashboardet (UX-004, DSH-007). */
  renderCell?(probability: number, impact: number): ReactNode;
}

/**
 * 5×5-matrix (UX-021): Probability lodret (5 øverst), Impact vandret. Hver celle viser `P×I`,
 * score og farvezone med tekst og symbol; farven kommer fra cellens data (MAT-007).
 */
export function MatrixGrid({ matrix, caption, onColorChange, renderCell }: MatrixGridProps) {
  const { t } = useTranslation();
  const label = useLevelLabel();
  const rows = [...LEVELS].reverse();

  return (
    <div className="matrix">
      <div className="matrix__body">
        <span className="matrix__axis matrix__axis--y" aria-hidden="true">
          {t('matrix.axis.probability')} →
        </span>
        <table className="matrix-grid">
          <caption className="visually-hidden">{caption}</caption>
          <thead>
            <tr>
              <td />
              {LEVELS.map((impact) => (
                <th key={impact} scope="col" className="matrix-grid__col">
                  <span className="matrix-grid__level">{impact}</span> {label(levelAt(matrix.impactLevels, impact))}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((probability) => (
              <tr key={probability}>
                <th scope="row" className="matrix-grid__row">
                  <span className="matrix-grid__level">{probability}</span>{' '}
                  {label(levelAt(matrix.probabilityLevels, probability))}
                </th>
                {LEVELS.map((impact) => {
                  const cell = cellAt(matrix.cells, probability, impact);
                  if (!cell) return <td key={impact} />;
                  const zone = t(`matrix.zone.${cell.color}`);
                  return (
                    <td key={impact} className={`matrix-cell zone zone--${cell.color}`} data-testid={`cell-${probability}-${impact}`}>
                      <span className="matrix-cell__coords">
                        P{probability}×I{impact}
                      </span>
                      <span className="matrix-cell__score">
                        <span className="visually-hidden">{t('matrix.score')} </span>
                        {cell.score}
                      </span>
                      {onColorChange ? (
                        <select
                          className="matrix-cell__select"
                          aria-label={t('matrix.cellColor', { probability, impact })}
                          value={cell.color}
                          onChange={(event) => onColorChange(probability, impact, event.target.value as RiskColor)}
                        >
                          {RISK_COLORS.map((color) => (
                            <option key={color} value={color}>
                              {t(`matrix.zone.${color}`)}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span className="matrix-cell__zone">
                          <span aria-hidden="true">{ZONE_SYMBOL[cell.color]}</span> {zone}
                        </span>
                      )}
                      {renderCell ? renderCell(probability, impact) : null}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="matrix__axis matrix__axis--x" aria-hidden="true">
        {t('matrix.axis.impact')} →
      </p>
      <ZoneLegend />
    </div>
  );
}

export function ZoneLegend() {
  const { t } = useTranslation();
  return (
    <ul className="zone-legend" aria-label={t('matrix.legend')}>
      {RISK_COLORS.map((color) => (
        <li key={color} className="zone-legend__item">
          <span className={`zone-legend__swatch zone zone--${color}`} aria-hidden="true">
            {ZONE_SYMBOL[color]}
          </span>
          {t(`matrix.zone.${color}`)}
        </li>
      ))}
    </ul>
  );
}
