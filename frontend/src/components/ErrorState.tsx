import { useTranslation } from 'react-i18next';

interface ErrorStateProps {
  /** Brugerrettet besked; standard er den generiske fejltekst. */
  message?: string;
  /** Korrelations-/trace-ID fra API'et (Problem.traceId), hvis leveret. */
  traceId?: string | null;
  onRetry?: () => void;
}

/** Fejltilstand (05 §6.2): brugerrettet tekst, reference og »Prøv igen«. Aldrig rå fejl. */
export function ErrorState({ message, traceId, onRetry }: ErrorStateProps) {
  const { t } = useTranslation();
  return (
    <section className="state-panel state-panel--error" role="alert" aria-labelledby="error-state-title">
      <h2 id="error-state-title">{t('state.error.title')}</h2>
      <p>{message ?? t('state.error.body')}</p>
      {traceId ? <p className="state-panel__reference">{t('state.error.reference', { traceId })}</p> : null}
      {onRetry ? (
        <button type="button" className="button button--primary" onClick={onRetry}>
          {t('state.error.retry')}
        </button>
      ) : null}
    </section>
  );
}
