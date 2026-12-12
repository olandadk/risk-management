/**
 * Typed API-klient. Typerne genereres fra docs/04-api-spec.yaml (src/api/generated) og må
 * ikke håndredigeres (CLAUDE.md §3).
 *
 * - `Authorization: Bearer` fra Entra (03: aldrig cookies/BFF).
 * - `Idempotency-Key` (UUID v4) på muterende POST, hvis kalderen ikke selv har sat en
 *   (genbruges så ved retry af samme brugerhandling, 05 §13.1).
 * - `If-Match` og `X-Tenant-ID` er påkrævede, typede header-parametre i den genererede klient
 *   for de operationer, der deklarerer dem; `ifMatch()` formaterer versionen (ADR-0001).
 */
import createClient, { type Client, type Middleware } from 'openapi-fetch';
import type { paths } from './generated/schema';
import { networkError, toApiProblemError } from './problem';

export const API_BASE_URL = '/api/v1';

export type ApiClient = Client<paths>;
export type AccessTokenProvider = () => Promise<string | null>;

const problemMiddleware: Middleware = {
  async onResponse({ response }) {
    if (!response.ok) throw await toApiProblemError(response);
    return undefined;
  },
  onError() {
    return networkError();
  },
};

function requestHeadersMiddleware(getAccessToken: AccessTokenProvider): Middleware {
  return {
    async onRequest({ request }) {
      const token = await getAccessToken();
      if (token) request.headers.set('Authorization', `Bearer ${token}`);
      if (request.method === 'POST' && !request.headers.has('Idempotency-Key')) {
        request.headers.set('Idempotency-Key', crypto.randomUUID());
      }
      return request;
    },
  };
}

/** `If-Match`-værdi for en ressourceversion (04 IfMatch: heltal, evt. i anførselstegn). */
export function ifMatch(version: number): string {
  if (!Number.isInteger(version) || version < 1) throw new RangeError('version skal være et heltal ≥ 1');
  return `"${version}"`;
}

export function createApiClient(
  options: { baseUrl?: string; fetch?: typeof fetch; getAccessToken?: AccessTokenProvider } = {},
): ApiClient {
  const client = createClient<paths>({
    baseUrl: options.baseUrl ?? API_BASE_URL,
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
  client.use(requestHeadersMiddleware(options.getAccessToken ?? (async () => null)));
  client.use(problemMiddleware);
  return client;
}
