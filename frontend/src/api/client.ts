/**
 * Typed API-klient. Typerne genereres fra docs/04-api-spec.yaml (src/api/generated) og
 * må ikke håndredigeres. Idempotency-Key/If-Match-middleware tilføjes sammen med den
 * første muterende operation (Fase 3, CLAUDE.md §3).
 */
import createClient, { type Client, type Middleware } from 'openapi-fetch';
import type { paths } from './generated/schema';
import { networkError, toApiProblemError } from './problem';

export const API_BASE_URL = '/api/v1';

const problemMiddleware: Middleware = {
  async onResponse({ response }) {
    if (!response.ok) throw await toApiProblemError(response);
    return undefined;
  },
  onError() {
    return networkError();
  },
};

export function createApiClient(options: { baseUrl?: string; fetch?: typeof fetch } = {}): Client<paths> {
  const client = createClient<paths>({
    baseUrl: options.baseUrl ?? API_BASE_URL,
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
  client.use(problemMiddleware);
  return client;
}

export const apiClient = createApiClient();
