import { useTranslation } from 'react-i18next';
import { Badge } from '../../components/Badge';
import type { RiskColor } from '../matrix/api';
import { ZONE_SYMBOL } from '../matrix/helpers';
import type { Rating, RiskStatus } from './api';

/** Statusbadge (05 §7.5): Kladde og Lukket markeres tydeligt (REG-006, REG-009). */
export function StatusBadge({ status }: { status: RiskStatus }) {
  const { t } = useTranslation();
  const tone = status === 'DRAFT' ? 'muted' : status === 'CLOSED' ? 'strong' : 'neutral';
  return <Badge tone={tone}>{t(`risk.status.${status}`)}</Badge>;
}

/**
 * Farvezone fra API/matrixdata (MAT-007, UX-A14) – altid med tekst og symbol, så farve aldrig er
 * eneste signal (05 §11.3).
 */
export function ZoneBadge({ color, label }: { color: RiskColor; label?: string }) {
  const { t } = useTranslation();
  return (
    <span className={`zone zone--${color} zone-badge`} data-zone={color}>
      <span aria-hidden="true">{ZONE_SYMBOL[color]}</span> {label ? `${label}: ` : ''}
      {t(`matrix.zone.${color}`)}
    </span>
  );
}

/** Score og aktuel farve for registerets Residual-kolonne. */
export function ScoreCell({ rating }: { rating: Rating | null | undefined }) {
  const { t } = useTranslation();
  if (!rating) return <span className="table__secondary">{t('risk.notAssessed')}</span>;
  return (
    <span className="score-cell">
      <span className="score-cell__value">{rating.score}</span> <ZoneBadge color={rating.currentColor} />
    </span>
  );
}
