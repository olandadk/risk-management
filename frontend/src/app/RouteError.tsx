import { isRouteErrorResponse, useRouteError } from 'react-router';
import { useTranslation } from 'react-i18next';
import { ApiProblemError } from '../api/problem';
import { ErrorState } from '../components/ErrorState';
import { ForbiddenState } from '../components/ForbiddenState';
import { NotFoundState } from '../components/NotFoundState';

/** Route-fejlgrænse: mapper fejl til neutrale tilstande uden rå tekniske detaljer. */
export function RouteError() {
  const error = useRouteError();
  const { t } = useTranslation();

  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundState />;
  if (error instanceof ApiProblemError) {
    if (error.kind === 'notFound') return <NotFoundState />;
    if (error.kind === 'forbidden') return <ForbiddenState />;
    return (
      <ErrorState
        message={t(`problem.${error.kind}`)}
        traceId={error.traceId}
        onRetry={() => window.location.reload()}
      />
    );
  }
  return <ErrorState onRetry={() => window.location.reload()} />;
}
