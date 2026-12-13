import { useTranslation } from 'react-i18next';
import { EmptyState } from '../../components/EmptyState';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import type { RiskDetail } from '../risks/api';
import { useFormatDate } from '../risks/helpers';
import { useAssessmentHistory } from './api';
import { RATING_KINDS } from './helpers';
import { RatingCard } from './RatingCard';

/**
 * UX-013 Vurderingshistorik: immutable versioner, nyeste først, med dato, bruger, enhed og
 * matrixversion. Udvidet visning bruger den farve, der var gældende ved gemning (MAT-023).
 * Opfølgningslog og auditspor hører til Fase 7/8 (F6-16).
 */
export function AssessmentHistory({ risk }: { risk: RiskDetail }) {
  const { t } = useTranslation();
  const formatDate = useFormatDate();
  const { activeTenant } = useSession();
  const history = useAssessmentHistory(activeTenant?.id ?? '', risk.id);

  if (!history.data) return <QueryState query={history} />;
  if (history.data.length === 0) return <EmptyState title={t('assessment.historyEmpty')} body={t('assessment.historyEmptyBody')} />;

  return (
    <section className="panel" aria-labelledby="history-title">
      <div className="panel__header">
        <h2 id="history-title" className="panel__title">
          {t('assessment.history')}
        </h2>
      </div>
      <ol className="history-list">
        {history.data.map((item) => (
          <li key={item.id}>
            <details className="history-item">
              <summary>
                {t('assessment.historySummary', {
                  version: item.versionNumber,
                  date: formatDate(item.savedAt, true),
                  user: item.savedBy.displayName,
                  unit: item.assessmentUnit.name,
                })}
              </summary>
              <p className="table__secondary">{t('assessment.matrixVersionId', { id: item.matrixVersionId })}</p>
              <div className="card-list rating-cards">
                {RATING_KINDS.map((kind) => (
                  <RatingCard key={kind} kind={kind} rating={item[kind]} historic />
                ))}
              </div>
            </details>
          </li>
        ))}
      </ol>
    </section>
  );
}
