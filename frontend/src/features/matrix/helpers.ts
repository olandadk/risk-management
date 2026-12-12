import { useTranslation } from 'react-i18next';
import type { MatrixCell, MatrixLevel, RiskColor } from './api';

/** Symbol pr. zone, så farve aldrig er eneste signal (05 §11.3, UX-A18). */
export const ZONE_SYMBOL: Record<RiskColor, string> = { GREEN: '○', YELLOW: '△', ORANGE: '◇', RED: '■' };

export interface MatrixData {
  probabilityLevels: MatrixLevel[];
  impactLevels: MatrixLevel[];
  cells: MatrixCell[];
}

/** Niveau-label på brugerens UI-sprog (MatrixLevel har labelDa/labelEn). */
export function useLevelLabel() {
  const { i18n } = useTranslation();
  const english = i18n.language.startsWith('en');
  return (level: MatrixLevel | undefined) => (level ? (english ? level.labelEn : level.labelDa) : '');
}

export function cellAt(cells: MatrixCell[], probability: number, impact: number): MatrixCell | undefined {
  return cells.find((c) => c.probability === probability && c.impact === impact);
}

export function levelAt(levels: MatrixLevel[], value: number): MatrixLevel | undefined {
  return levels.find((l) => l.value === value);
}
