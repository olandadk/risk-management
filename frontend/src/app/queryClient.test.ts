import { describe, expect, it } from 'vitest';
import { ApiProblemError } from '../api/problem';
import { createQueryClient } from './queryClient';

describe('queryClient', () => {
  const retry = createQueryClient().getDefaultOptions().queries?.retry as (n: number, e: unknown) => boolean;

  it.each(['forbidden', 'notFound', 'unauthorized', 'validation'] as const)('genforsøger ikke %s', (kind) => {
    expect(retry(0, new ApiProblemError(kind, null, null, null))).toBe(false);
  });

  it('genforsøger server- og netværksfejl højst to gange', () => {
    const error = new ApiProblemError('network', null, null, null);
    expect(retry(0, error)).toBe(true);
    expect(retry(2, error)).toBe(false);
  });
});
