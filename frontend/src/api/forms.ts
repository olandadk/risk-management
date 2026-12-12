/**
 * Hjælpere til mutationer og formularer: feltfejl fra Problem.errors (05 §6.3, §13.3),
 * idempotency-nøgle pr. brugerhandling (05 §13.1) og hentning af alle sider (04 PageMeta).
 */
import { useCallback, useState } from 'react';
import type { components } from './generated/schema';
import { ApiProblemError } from './problem';

type PageMeta = components['schemas']['PageMeta'];

/** Én nøgle pr. brugerhandling; genbruges ved retry af samme handling og fornys efter succes. */
export function useIdempotencyKey(): { key: string; renew(): void } {
  const [key, setKey] = useState(() => crypto.randomUUID());
  const renew = useCallback(() => setKey(crypto.randomUUID()), []);
  return { key, renew };
}

/** Problem.errors[].path (fx `body.code`) → formularfeltnavn (`code`). */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiProblemError) || !error.problem?.errors) return {};
  const result: Record<string, string> = {};
  for (const item of error.problem.errors) {
    const field = item.path.replace(/^body\./, '');
    if (field && !result[field]) result[field] = item.message;
  }
  return result;
}

export function problemKind(error: unknown): ApiProblemError['kind'] | null {
  return error instanceof ApiProblemError ? error.kind : null;
}

/** Hent alle sider af en cursor-pagineret liste (MVP-kapacitet: ≤100 brugere pr. tenant). */
export async function fetchAllPages<T>(
  load: (cursor: string | undefined) => Promise<{ items: T[]; meta: PageMeta } | undefined>,
  maxPages = 50,
): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | undefined;
  for (let i = 0; i < maxPages; i += 1) {
    const page = await load(cursor);
    if (!page) break;
    items.push(...page.items);
    if (!page.meta.hasMore || !page.meta.nextCursor) break;
    cursor = page.meta.nextCursor;
  }
  return items;
}

export const PAGE_LIMIT = 200;

/** openapi-fetch returnerer `data` som valgfri; middleware kaster ved fejl, så den findes. */
export function required<T>(data: T | undefined): T {
  if (data === undefined) throw new ApiProblemError('server', null, null, null);
  return data;
}
