import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import type { components } from '../../api/generated/schema';
import { FakeAuthService, json, makeServices, me, problem, TENANT_A, tenant } from '../../test/fakes';
import { renderRoute } from '../../test/render';

type Program = components['schemas']['Program'];
type Project = components['schemas']['Project'];
type TenantMember = components['schemas']['TenantMember'];
type UnitMember = components['schemas']['UnitMember'];

const PROGRAM_ID = '44444444-4444-4444-8444-444444444444';
const PROJECT_ID = '55555555-5555-4555-8555-555555555555';
const ADA = '33333333-3333-4333-8333-333333333333';
const BOB = '66666666-6666-4666-8666-666666666666';

const program: Program = {
  id: PROGRAM_ID,
  unitType: 'PROGRAM',
  code: 'DIGI',
  name: 'Digitalisering',
  description: null,
  isActive: true,
  createdAt: '2026-12-12T00:00:00Z',
  version: 1,
};

const project: Project = {
  id: PROJECT_ID,
  unitType: 'PROJECT',
  code: 'ERP-01',
  name: 'Nyt ERP',
  description: null,
  program: { id: PROGRAM_ID, unitType: 'PROGRAM', code: 'DIGI', name: 'Digitalisering' },
  isActive: true,
  createdAt: '2026-12-12T00:00:00Z',
  version: 3,
};

const tenantMembers: TenantMember[] = [
  {
    id: ADA,
    user: { id: ADA, displayName: 'Ada Admin', email: 'ada@example.test', isActive: true },
    role: 'TENANT_ADMIN',
    isActive: true,
    createdAt: '2026-12-12T00:00:00Z',
    version: 2,
  },
  {
    id: BOB,
    user: { id: BOB, displayName: 'Bob Bruger', email: null, isActive: true },
    role: 'MEMBER',
    isActive: true,
    createdAt: '2026-12-12T00:00:00Z',
    version: 5,
  },
];

const bob = tenantMembers[1] as TenantMember;

const unitMembers: UnitMember[] = [
  {
    id: ADA,
    user: { id: ADA, displayName: 'Ada Admin', email: 'ada@example.test', isActive: true },
    role: 'UNIT_ADMIN',
    isActive: true,
    version: 1,
  },
];

function page<T>(items: T[]) {
  return () => json({ items, meta: { limit: 200, hasMore: false, nextCursor: null } });
}

const baseHandlers = {
  'GET /me': () => json(me()),
  [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
  'GET /programs': page([program]),
  'GET /projects': page([project]),
  [`GET /tenants/${TENANT_A}/members`]: page(tenantMembers),
  [`GET /units/PROJECT/${PROJECT_ID}/members`]: page(unitMembers),
};

const memberMe = me({
  tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'MEMBER', preferredLanguage: 'da' }],
});

beforeEach(() => sessionStorage.clear());

describe('UX-003 enhedsvalg', () => {
  it('viser programmer og projekter i sektioner med kode og programtilknytning', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/select-unit', { services });
    const projects = await screen.findByRole('region', { name: 'Projekter' });
    expect(within(projects).getByText('Nyt ERP')).toBeInTheDocument();
    expect(within(projects).getByText('Kode: ERP-01')).toBeInTheDocument();
    expect(within(projects).getByText('Program: Digitalisering')).toBeInTheDocument();
    const programs = screen.getByRole('region', { name: 'Programmer' });
    expect(within(programs).getByText('Digitalisering')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Opret program eller projekt' })).toBeInTheDocument();
  });

  it('søger på navn og kode og viser ingen-resultater med ryd søgning', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/select-unit', { services });
    const search = await screen.findByLabelText('Søg på navn eller kode');
    await userEvent.type(search, 'erp-01');
    expect(screen.queryByRole('region', { name: 'Programmer' })).not.toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Projekter' })).toBeInTheDocument();
    await userEvent.clear(search);
    await userEvent.type(search, 'findes ikke');
    expect(screen.getByRole('heading', { name: 'Ingen resultater' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Ryd søgning' }));
    expect(screen.getByRole('region', { name: 'Programmer' })).toBeInTheDocument();
  });

  it('valg af enhed åbner enhedens side og gemmer kun et hint', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    const { router } = renderRoute('/select-unit', { services });
    await userEvent.click(await screen.findByRole('button', { name: /Nyt ERP/ }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${PROJECT_ID}/dashboard`));
    expect(await screen.findByRole('heading', { level: 1, name: 'Nyt ERP' })).toBeInTheDocument();
    expect(sessionStorage.getItem('risk.activeUnitId')).toBe(PROJECT_ID);
    const banner = document.querySelector<HTMLElement>('header.topbar');
    expect(banner && within(banner).getByText('Nyt ERP')).toBeInTheDocument();
  });

  it('startsiden fortsætter til senest gyldige enhed', async () => {
    sessionStorage.setItem('risk.activeUnitId', PROGRAM_ID);
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    const { router } = renderRoute('/', { services });
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${PROGRAM_ID}/dashboard`));
  });

  it('et ukendt enheds-hint er ikke autoritativt (UX-A01)', async () => {
    sessionStorage.setItem('risk.activeUnitId', '99999999-9999-4999-8999-999999999999');
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    const { router } = renderRoute('/', { services });
    await waitFor(() => expect(router.state.location.pathname).toBe('/select-unit'));
  });

  it('utilgængelig enhed i URL giver neutral 404 uden metadata (UX-A03)', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/u/99999999-9999-4999-8999-999999999999/dashboard', { services });
    expect(await screen.findByRole('heading', { name: 'Siden blev ikke fundet' })).toBeInTheDocument();
  });

  it('almindeligt medlem uden enheder ser kontakt-administrator og ingen opret-handling', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      'GET /me': () => json(memberMe),
      'GET /programs': page([]),
      'GET /projects': page([]),
      [`GET /tenants/${TENANT_A}/members`]: () => problem(403, 'FORBIDDEN'),
    });
    renderRoute('/select-unit', { services });
    expect(await screen.findByRole('heading', { name: 'Du har ikke adgang til et program eller projekt' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Opret program eller projekt' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Brugere og roller' })).not.toBeInTheDocument();
  });
});

describe('UX-017 programmer og projekter', () => {
  it('kun virksomhedsadministrator har adgang (UX-A04)', async () => {
    const { services } = makeServices(new FakeAuthService(), { ...baseHandlers, 'GET /me': () => json(memberMe) });
    renderRoute('/admin/units', { services });
    expect(await screen.findByRole('heading', { name: 'Ingen adgang' })).toBeInTheDocument();
  });

  it('viser type, navn, kode, program og status', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/admin/units', { services });
    const table = await screen.findByRole('table');
    const headers = within(table)
      .getAllByRole('columnheader')
      .map((h) => h.textContent);
    expect(headers.slice(0, 5)).toEqual(['Type', 'Navn', 'Kode', 'Program', 'Status']);
    const row = within(table).getByText('Nyt ERP').closest('tr');
    expect(row && within(row).getByText('ERP-01')).toBeInTheDocument();
    expect(row && within(row).getByText('Aktiv')).toBeInTheDocument();
  });

  it('opretter projekt med validering, idempotency-nøgle og første administrator', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      'POST /projects': () => json({ ...project, id: '77777777-7777-4777-8777-777777777777', code: 'NY', name: 'Nyt' }, 201),
    });
    renderRoute('/admin/units', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Opret program eller projekt' }));
    const dialog = await screen.findByRole('dialog', { name: 'Opret program eller projekt' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));
    const summary = await within(dialog).findByRole('alert');
    expect(within(summary).getByRole('link', { name: /Navn: Feltet skal udfyldes/ })).toBeInTheDocument();
    expect(requests.some((r) => r.method === 'POST')).toBe(false);

    await userEvent.click(within(dialog).getByRole('radio', { name: 'Projekt' }));
    await userEvent.type(within(dialog).getByLabelText(/^Navn/), 'Nyt');
    await userEvent.type(within(dialog).getByLabelText(/^Kode/), 'NY');
    await userEvent.selectOptions(within(dialog).getByRole('combobox', { name: /^Program/ }), PROGRAM_ID);
    await userEvent.selectOptions(within(dialog).getByLabelText(/^Første administrator/), BOB);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));

    expect(await screen.findByText('Nyt er oprettet.')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST');
    expect(post?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(post?.headers.get('X-Tenant-ID')).toBe(TENANT_A);
    expect(await post?.json()).toEqual({ code: 'NY', name: 'Nyt', administratorUserId: BOB, programId: PROGRAM_ID });
  });

  it('409 ved optaget kode vises uden rå serverdetaljer', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      'POST /programs': () => problem(409, 'CONFLICT'),
    });
    renderRoute('/admin/units?create=1', { services });
    const dialog = await screen.findByRole('dialog');
    await userEvent.type(within(dialog).getByLabelText(/^Navn/), 'Andet');
    await userEvent.type(within(dialog).getByLabelText(/^Kode/), 'DIGI');
    await userEvent.selectOptions(within(dialog).getByLabelText(/^Første administrator/), ADA);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));
    expect(await within(dialog).findByText(/Koden er allerede i brug/)).toBeInTheDocument();
  });

  it('redigering sender If-Match og viser genindlæs ved 412', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`PATCH /projects/${PROJECT_ID}`]: () => problem(412, 'PRECONDITION_FAILED'),
    });
    renderRoute('/admin/units', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Redigér Nyt ERP' }));
    const dialog = await screen.findByRole('dialog', { name: 'Redigér Nyt ERP' });
    expect(within(dialog).getByLabelText(/^Kode/)).toHaveAttribute('readonly');
    const name = within(dialog).getByLabelText(/^Navn/);
    await userEvent.clear(name);
    await userEvent.type(name, 'ERP v2');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Gem' }));
    expect(await within(dialog).findByRole('button', { name: 'Genindlæs seneste version' })).toBeInTheDocument();
    const patch = requests.find((r) => r.method === 'PATCH');
    expect(patch?.headers.get('If-Match')).toBe('"3"');
    expect(await patch?.json()).toEqual({ name: 'ERP v2' });
  });
});

describe('UX-018 brugere og roller', () => {
  it('deaktivering kræver bekræftelse med brugerens navn og sender If-Match', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`PATCH /tenants/${TENANT_A}/members/${BOB}`]: () => json({ ...bob, isActive: false, version: 6 }),
    });
    renderRoute('/admin/users', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Deaktivér Bob Bruger' }));
    const dialog = await screen.findByRole('dialog', { name: 'Deaktivér bruger' });
    expect(within(dialog).getByText(/Bob Bruger mister adgang til Alpha A\/S/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Deaktivér' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const patch = requests.find((r) => r.method === 'PATCH');
    expect(patch?.headers.get('If-Match')).toBe('"5"');
    expect(await patch?.json()).toEqual({ isActive: false });
  });

  it('409 ved sidste virksomhedsadministrator forklares', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`PATCH /tenants/${TENANT_A}/members/${ADA}`]: () => problem(409, 'CONFLICT'),
    });
    renderRoute('/admin/users', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Skift rolle for Ada Admin' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.selectOptions(within(dialog).getByLabelText(/^Rolle/), 'MEMBER');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Gem' }));
    expect(await within(dialog).findByText(/mindst én aktiv virksomhedsadministrator/)).toBeInTheDocument();
  });

  it('rollevalg indeholder kun kontraktens roller (ingen Viewer)', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/admin/users', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Skift rolle for Bob Bruger' }));
    const options = within(await screen.findByRole('dialog')).getAllByRole('option').map((o) => o.textContent);
    expect(options).toEqual(['Virksomhedsadministrator', 'Medlem']);
  });

  it('tilføjer bruger med Entra objekt-ID og validerer GUID', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`POST /tenants/${TENANT_A}/members`]: () =>
        json({ ...bob, id: 'c', user: { ...bob.user, displayName: 'Cleo' } }, 201),
    });
    renderRoute('/admin/users', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Tilføj bruger' }));
    const dialog = await screen.findByRole('dialog', { name: 'Tilføj bruger' });
    await userEvent.type(within(dialog).getByLabelText(/^Entra objekt-ID/), 'ikke-en-guid');
    await userEvent.type(within(dialog).getByLabelText(/^Visningsnavn/), 'Cleo');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Tilføj' }));
    expect(await within(dialog).findByRole('link', { name: /Angiv et gyldigt Entra objekt-ID/ })).toBeInTheDocument();
    const oid = within(dialog).getByLabelText(/^Entra objekt-ID/);
    await userEvent.clear(oid);
    await userEvent.type(oid, '88888888-8888-4888-8888-888888888888');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Tilføj' }));
    expect(await screen.findByText('Cleo er tilføjet.')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST');
    expect(await post?.json()).toEqual({
      entraObjectId: '88888888-8888-4888-8888-888888888888',
      displayName: 'Cleo',
      email: null,
      role: 'MEMBER',
    });
  });
});

describe('UX-018 enhedsmedlemmer', () => {
  it('tilføjer eksisterende tenantbruger til enheden', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`POST /units/PROJECT/${PROJECT_ID}/members`]: () =>
        json({ id: BOB, user: bob.user, role: 'USER', isActive: true, version: 1 }, 201),
    });
    renderRoute(`/u/${PROJECT_ID}/settings/members`, { services });
    const picker = await screen.findByLabelText(/^Bruger/);
    // Ada er allerede medlem og tilbydes ikke igen.
    expect(within(picker).queryByRole('option', { name: /Ada Admin/ })).not.toBeInTheDocument();
    await within(picker).findByRole('option', { name: 'Bob Bruger' });
    await userEvent.selectOptions(picker, BOB);
    await userEvent.click(screen.getByRole('button', { name: 'Tilføj' }));
    expect(await screen.findByText('Bob Bruger er tilføjet til Nyt ERP.')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST');
    expect(post?.headers.get('Idempotency-Key')).toBeTruthy();
    expect(await post?.json()).toEqual({ userId: BOB, role: 'USER' });
  });

  it('fjern adgang kræver bekræftelse; 409 for primær administrator forklares', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`PATCH /units/PROJECT/${PROJECT_ID}/members/${ADA}`]: () => problem(409, 'CONFLICT'),
    });
    renderRoute(`/u/${PROJECT_ID}/settings/members`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Fjern adgang for Ada Admin' }));
    const dialog = await screen.findByRole('dialog', { name: 'Fjern adgang' });
    expect(within(dialog).getByText(/Ada Admin mister adgang til Nyt ERP/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Fjern adgang' }));
    expect(await within(dialog).findByText(/primære administrator/)).toBeInTheDocument();
  });

  it('almindelig bruger ser medlemmer uden administrationskontroller', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      'GET /me': () => json(memberMe),
      [`GET /tenants/${TENANT_A}/members`]: () => problem(403, 'FORBIDDEN'),
    });
    renderRoute(`/u/${PROJECT_ID}/settings/members`, { services });
    expect(await screen.findByText('Ada Admin')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Fjern adgang/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Tilføj medlem' })).not.toBeInTheDocument();
  });
});
