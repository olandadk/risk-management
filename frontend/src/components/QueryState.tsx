import { useTranslation } from 'react-i18next';
import { ApiProblemError } from '../api/problem';
import { ErrorState } from './ErrorState';
import { ForbiddenState } from './ForbiddenState';
import { LoadingSkeleton } from './LoadingSkeleton';
import { NotFoundState } from './NotFoundState';

interface QueryLike {
  isPending: boolean;
  error: unknown;
  refetch(): unknown;
}

/**
 * Datatilstande (05 §6.2): skeleton ved initial loading; neutral 403/404; fejl med reference og
 * »Prøv igen«. Returnerer `null`, når data kan vises.
 */
export function QueryState({ query, lines }: { query: QueryLike; lines?: number }) {
  const { t } = useTranslation();
  if (query.error) {
    const error = query.error instanceof ApiProblemError ? query.error : null;
    if (error?.kind === 'forbidden') return <ForbiddenState />;
    if (error?.kind === 'notFound') return <NotFoundState />;
    return (
      <ErrorState
        message={error ? t(`problem.${error.kind}`) : undefined}
        traceId={error?.traceId}
        onRetry={() => void query.refetch()}
      />
    );
  }
  if (query.isPending) return <LoadingSkeleton lines={lines} />;
  return null;
}
