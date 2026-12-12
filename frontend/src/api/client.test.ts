import { describe, expect, it } from 'vitest';
import { createApiClient, ifMatch } from './client';
import { ApiProblemError } from './problem';
import { fakeApi, json, problem, TENANT_A } from '../test/fakes';

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function client(handlers: Parameters<typeof fakeApi>[0], token: string | null = 'tok-1') {
  const api = fakeApi(handlers);
  return {
    requests: api.requests,
    client: createApiClient({ baseUrl: 'http://localhost/api/v1', fetch: api.fetch, getAccessToken: async () => token }),
  };
}

describe('API-klient', () => {
  it('sender Bearer-token og ingen Idempotency-Key på GET/PATCH', async () => {
    const { client: api, requests } = client({
      'GET /me': () => json({}),
      [`PATCH /tenants/${TENANT_A}`]: () => json({}),
    });
    await api.GET('/me');
    await api.PATCH('/tenants/{tenantId}', {
      params: { path: { tenantId: TENANT_A }, header: { 'X-Tenant-ID': TENANT_A, 'If-Match': ifMatch(3) } },
      body: { name: 'x' },
    });
    expect(requests.map((r) => r.headers.get('Authorization'))).toEqual(['Bearer tok-1', 'Bearer tok-1']);
    expect(requests.every((r) => !r.headers.has('Idempotency-Key'))).toBe(true);
    expect(requests[1]?.headers.get('If-Match')).toBe('"3"');
    expect(requests[1]?.headers.get('X-Tenant-ID')).toBe(TENANT_A);
  });

  it('sender ingen Authorization uden token', async () => {
    const { client: api, requests } = client({ 'GET /me': () => json({}) }, null);
    await api.GET('/me');
    expect(requests[0]?.headers.has('Authorization')).toBe(false);
  });

  it('tilføjer en UUID v4 Idempotency-Key på POST og bevarer en eksisterende', async () => {
    const path = `/tenants/${TENANT_A}/onboarding/complete`;
    const { client: api, requests } = client({ [`POST ${path}`]: () => json({}) });
    // Den genererede type kræver headeren; her udelades den bevidst for at teste middleware.
    const withoutKey = { 'X-Tenant-ID': TENANT_A } as { 'X-Tenant-ID': string; 'Idempotency-Key': string };
    const params = { path: { tenantId: TENANT_A }, header: withoutKey };
    await api.POST('/tenants/{tenantId}/onboarding/complete', { params, body: { skipped: true } });
    await api.POST('/tenants/{tenantId}/onboarding/complete', {
      params: { ...params, header: { ...withoutKey, 'Idempotency-Key': 'retry-key-123' } },
      body: { skipped: true },
    });
    expect(requests[0]?.headers.get('Idempotency-Key')).toMatch(UUID_V4);
    expect(requests[1]?.headers.get('Idempotency-Key')).toBe('retry-key-123');
  });

  it('mapper problem responses til ApiProblemError med kode', async () => {
    const { client: api } = client({ 'GET /me': () => problem(403, 'NO_ACTIVE_PROFILE') });
    const error = await api.GET('/me').catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiProblemError);
    expect((error as ApiProblemError).problem?.code).toBe('NO_ACTIVE_PROFILE');
    expect((error as ApiProblemError).kind).toBe('forbidden');
  });

  it('ifMatch formaterer og validerer versionen', () => {
    expect(ifMatch(1)).toBe('"1"');
    expect(() => ifMatch(0)).toThrow(RangeError);
    expect(() => ifMatch(1.5)).toThrow(RangeError);
  });
});
