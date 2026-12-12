import type { TFunction } from 'i18next';
import { ApiProblemError } from '../api/problem';

/** `aria-describedby`/`aria-invalid` for et input i et `Field` (05 §12 pkt. 4). */
export function describedBy(id: string, { help, error }: { help?: boolean; error?: string }) {
  const ids = [help ? `${id}-help` : null, error ? `${id}-error` : null].filter(Boolean).join(' ');
  return { 'aria-describedby': ids || undefined, 'aria-invalid': error ? true : undefined } as const;
}

/**
 * Brugerrettet tekst for en mislykket mutation (05 §9, §13.3). 409 kan få en kontekstspecifik
 * tekst; rå serverdetaljer vises aldrig.
 */
export function mutationMessage(error: unknown, t: TFunction, conflictKey?: string): string {
  if (!(error instanceof ApiProblemError)) return t('problem.network');
  if (error.kind === 'preconditionFailed') return t('concurrency.message');
  if (error.kind === 'conflict' && conflictKey) return t(conflictKey);
  return t(`problem.${error.kind}`);
}

export function isPreconditionFailed(error: unknown): boolean {
  return error instanceof ApiProblemError && error.kind === 'preconditionFailed';
}

interface QueryLike {
  isPending: boolean;
  error: unknown;
}

/** Om en forespørgsel stadig indlæser eller fejlede (05 §6.2). */
export function hasQueryState(query: QueryLike): boolean {
  return Boolean(query.error) || query.isPending;
}
