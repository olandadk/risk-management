import { QueryClient } from '@tanstack/react-query';
import { ApiProblemError, type ProblemKind } from '../api/problem';

const NON_RETRYABLE: ReadonlySet<ProblemKind> = new Set([
  'unauthorized',
  'forbidden',
  'notFound',
  'validation',
  'conflict',
  'preconditionFailed',
]);

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (failureCount, error) =>
          !(error instanceof ApiProblemError && NON_RETRYABLE.has(error.kind)) && failureCount < 2,
      },
    },
  });
}
