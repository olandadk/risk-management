import { vi } from 'vitest';
import { createApiClient } from '../api/client';
import type { components } from '../api/generated/schema';
import type { Services } from '../app/services';
import type { AuthService } from '../auth/authService';

export type MeContext = components['schemas']['MeContext'];
export type Tenant = components['schemas']['Tenant'];

export class FakeAuthService implements AuthService {
  isConfigured = true;
  loginFailed = false;
  authenticated: boolean;
  login = vi.fn(async () => undefined);
  logout = vi.fn(async () => {
    this.authenticated = false;
  });

  constructor(authenticated = true) {
    this.authenticated = authenticated;
  }

  isAuthenticated(): boolean {
    return this.authenticated;
  }

  async getAccessToken(): Promise<string | null> {
    return this.authenticated ? 'fake-access-token' : null;
  }
}

type Handler = (request: Request) => Response | Promise<Response>;

export function json(body: unknown, status = 200, contentType = 'application/json'): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': contentType } });
}

export function problem(status: number, code: string): Response {
  return json(
    { type: 'about:blank', title: 'Error', status, code, traceId: `trace-${status}` },
    status,
    'application/problem+json',
  );
}

/** Fake API: nøgle `METHOD /path` (uden /api/v1). Alle requests registreres. */
export function fakeApi(handlers: Record<string, Handler>) {
  const requests: Request[] = [];
  const fetchImpl = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(input, init);
    requests.push(request.clone());
    const path = new URL(request.url).pathname.replace(/^\/api\/v1/, '');
    const handler = handlers[`${request.method} ${path}`];
    return handler ? handler(request) : problem(404, 'NOT_FOUND');
  }) as typeof fetch;
  return { fetch: fetchImpl, requests };
}

export function makeServices(auth: AuthService, handlers: Record<string, Handler> = {}) {
  const api = fakeApi(handlers);
  const services: Services = {
    auth,
    api: createApiClient({
      baseUrl: 'http://localhost/api/v1',
      fetch: api.fetch,
      getAccessToken: () => auth.getAccessToken(),
    }),
  };
  return { services, requests: api.requests };
}

export const TENANT_A = '11111111-1111-4111-8111-111111111111';
export const TENANT_B = '22222222-2222-4222-8222-222222222222';

export function me(overrides: Partial<MeContext> = {}): MeContext {
  return {
    user: { id: '33333333-3333-4333-8333-333333333333', displayName: 'Ada Admin', email: null, isActive: true },
    tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'TENANT_ADMIN', preferredLanguage: 'da' }],
    preferredLanguage: 'da',
    ...overrides,
  };
}

export function tenant(id: string, name: string): Tenant {
  return {
    id,
    name,
    isActive: true,
    branding: { logoUrl: null, primaryColor: null },
    createdAt: '2026-12-12T00:00:00Z',
    version: 1,
  };
}
