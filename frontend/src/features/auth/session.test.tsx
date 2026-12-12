import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { renderRoute } from '../../test/render';
import {
  FakeAuthService,
  json,
  makeServices,
  me,
  problem,
  TENANT_A,
  TENANT_B,
  tenant,
} from '../../test/fakes';

const twoTenants = me({
  tenants: [
    { id: TENANT_A, name: 'Alpha A/S', tenantRole: 'TENANT_ADMIN', preferredLanguage: 'da' },
    { id: TENANT_B, name: 'Beta ApS', tenantRole: 'MEMBER', preferredLanguage: 'da' },
  ],
});

const emptyPage = () => json({ items: [], meta: { limit: 200, hasMore: false, nextCursor: null } });

const tenantHandlers = {
  [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
  [`GET /tenants/${TENANT_B}`]: () => json(tenant(TENANT_B, 'Beta ApS')),
  'GET /programs': emptyPage,
  'GET /projects': emptyPage,
};

const UNIT_SELECT = 'Vælg program eller projekt';

beforeEach(() => sessionStorage.clear());

describe('UX-001 login og callback', () => {
  it('uautentificeret bruger sendes til login uden lokale loginfelter', async () => {
    const auth = new FakeAuthService(false);
    const { container } = renderRoute('/', { services: makeServices(auth).services });
    const button = await screen.findByRole('button', { name: 'Log ind med Microsoft' });
    expect(container.querySelector('input[type="password"], input[type="email"]')).toBeNull();
    await userEvent.click(button);
    expect(auth.login).toHaveBeenCalledOnce();
  });

  it('viser neutral fejl ved afvist login og manglende konfiguration', async () => {
    const auth = new FakeAuthService(false);
    auth.loginFailed = true;
    auth.isConfigured = false;
    renderRoute('/login', { services: makeServices(auth).services });
    expect(await screen.findByText(/Login blev afvist/)).toBeInTheDocument();
    expect(screen.getByText(/Login er ikke konfigureret/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Log ind med Microsoft' })).not.toBeInTheDocument();
  });

  it('callback sender en logget ind bruger videre til enhedsvalg', async () => {
    const { services } = makeServices(new FakeAuthService(), { 'GET /me': () => json(me()), ...tenantHandlers });
    const { router } = renderRoute('/auth/callback', { services });
    expect(await screen.findByRole('heading', { level: 1, name: UNIT_SELECT })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/select-unit');
  });

  it('ingen aktiv profil viser kontakt-administrator uden ny login-løkke', async () => {
    const auth = new FakeAuthService();
    const { services } = makeServices(auth, { 'GET /me': () => problem(403, 'NO_ACTIVE_PROFILE') });
    renderRoute('/', { services });
    expect(await screen.findByRole('heading', { name: 'Ingen adgang til en virksomhed' })).toBeInTheDocument();
    expect(screen.getByText(/Kontakt din administrator/)).toBeInTheDocument();
    expect(auth.login).not.toHaveBeenCalled();
  });

  it('401 fra getMe sender brugeren til login', async () => {
    const { services } = makeServices(new FakeAuthService(), { 'GET /me': () => problem(401, 'UNAUTHORIZED') });
    const { router } = renderRoute('/', { services });
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'));
  });
});

describe('UX-002 tenantvalg og app-shell', () => {
  it('én profil fortsætter direkte og viser aktiv tenant og bruger i shellen', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      'GET /me': () => json(me()),
      ...tenantHandlers,
    });
    renderRoute('/', { services });
    expect(await screen.findByRole('heading', { level: 1, name: UNIT_SELECT })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Der er endnu ingen programmer eller projekter' })).toBeInTheDocument();
    const banner = document.querySelector<HTMLElement>('header.topbar');
    if (!banner) throw new Error('topbar mangler');
    expect(within(banner).getByText('Alpha A/S')).toBeInTheDocument();
    expect(within(banner).getByText('Ada Admin')).toBeInTheDocument();
    const tenantRequest = requests.find((r) => r.url.endsWith(`/tenants/${TENANT_A}`));
    expect(tenantRequest?.headers.get('X-Tenant-ID')).toBe(TENANT_A);
    expect(tenantRequest?.headers.get('Authorization')).toBe('Bearer fake-access-token');
  });

  it('flere profiler kræver tenantvalg med rolle; valget åbner enhedsvalg', async () => {
    const { services } = makeServices(new FakeAuthService(), { 'GET /me': () => json(twoTenants), ...tenantHandlers });
    const { router } = renderRoute('/', { services });
    expect(await screen.findByRole('heading', { name: 'Vælg virksomhed' })).toBeInTheDocument();
    const list = screen.getByRole('list', { name: 'Virksomheder' });
    expect(within(list).getByRole('button', { name: /Alpha A\/S.*Virksomhedsadministrator/ })).toBeInTheDocument();
    await userEvent.click(within(list).getByRole('button', { name: /Beta ApS.*Medlem/ }));
    expect(await screen.findByRole('heading', { level: 1, name: UNIT_SELECT })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/select-unit');
  });

  it('browserens tenant-hint er ikke autoritativt for ukendte tenants', async () => {
    sessionStorage.setItem('risk.activeTenantId', '99999999-9999-4999-8999-999999999999');
    const { services, requests } = makeServices(new FakeAuthService(), {
      'GET /me': () => json(twoTenants),
      ...tenantHandlers,
    });
    renderRoute('/', { services });
    expect(await screen.findByRole('heading', { name: 'Vælg virksomhed' })).toBeInTheDocument();
    expect(requests.some((r) => r.url.includes('99999999'))).toBe(false);
  });

  it('tenantskift rydder tenantcache (UX-A02)', async () => {
    const { services } = makeServices(new FakeAuthService(), { 'GET /me': () => json(twoTenants), ...tenantHandlers });
    const { queryClient } = renderRoute('/select-tenant', { services });
    await userEvent.click(await screen.findByRole('button', { name: /Alpha A\/S/ }));
    expect(await screen.findByRole('heading', { level: 1, name: UNIT_SELECT })).toBeInTheDocument();
    expect(queryClient.getQueryData(['tenant', TENANT_A, 'config'])).toBeDefined();

    await userEvent.click(screen.getByText('Ada Admin'));
    await userEvent.click(screen.getByRole('button', { name: 'Skift virksomhed' }));
    expect(await screen.findByRole('heading', { name: 'Vælg virksomhed' })).toBeInTheDocument();
    expect(queryClient.getQueryCache().findAll({ queryKey: ['tenant'] })).toHaveLength(0);
    expect(queryClient.getQueryData(['me'])).toBeDefined();
  });

  it('log ud rydder al cache og kalder Entra-logout', async () => {
    const auth = new FakeAuthService();
    const { services } = makeServices(auth, { 'GET /me': () => json(me()), ...tenantHandlers });
    const { queryClient } = renderRoute('/', { services });
    await screen.findByRole('heading', { level: 1, name: UNIT_SELECT });
    await userEvent.click(screen.getByText('Ada Admin'));
    await userEvent.click(screen.getByRole('button', { name: 'Log ud' }));
    expect(auth.logout).toHaveBeenCalledOnce();
    expect(queryClient.getQueryCache().findAll({ queryKey: ['tenant'] })).toHaveLength(0);
    expect(sessionStorage.getItem('risk.activeTenantId')).toBeNull();
  });
});

describe('sprog i brugerprofilen (I18N-003)', () => {
  it('profilsprog fra getMe anvendes efter login', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      'GET /me': () => json(me({ preferredLanguage: 'en' })),
      ...tenantHandlers,
    });
    renderRoute('/', { services });
    expect(await screen.findByRole('heading', { name: 'There are no programmes or projects yet' })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('en');
  });

  it('sprogskift gemmes via updateMyPreferences', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      'GET /me': () => json(me()),
      'PATCH /me/preferences': () => json(me({ preferredLanguage: 'en' })),
      ...tenantHandlers,
    });
    renderRoute('/', { services });
    await screen.findByRole('heading', { level: 1, name: UNIT_SELECT });
    await userEvent.click(screen.getByRole('button', { name: 'English' }));
    await waitFor(() => expect(requests.some((r) => r.method === 'PATCH')).toBe(true));
    const patch = requests.find((r) => r.method === 'PATCH');
    expect(await patch?.json()).toEqual({ preferredLanguage: 'en' });
    expect(patch?.headers.has('If-Match')).toBe(false);
    expect(await screen.findByRole('heading', { name: 'There are no programmes or projects yet' })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('en');
  });

  it('fejl ved gem af sprog vises, og det gemte profilsprog bevares', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      'GET /me': () => json(me()),
      'PATCH /me/preferences': () => problem(422, 'VALIDATION_FAILED'),
      ...tenantHandlers,
    });
    renderRoute('/', { services });
    await screen.findByRole('heading', { level: 1, name: UNIT_SELECT });
    await userEvent.click(screen.getByRole('button', { name: 'English' }));
    expect(await screen.findByText('Sprogvalget kunne ikke gemmes i din profil.')).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('da');
  });
});
