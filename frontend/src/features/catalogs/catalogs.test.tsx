import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import type { components } from '../../api/generated/schema';
import { FakeAuthService, json, makeServices, me, problem, TENANT_A, tenant } from '../../test/fakes';
import { renderRoute } from '../../test/render';

type RiskObjective = components['schemas']['RiskObjective'];
type RiskCategory = components['schemas']['RiskCategory'];
type Project = components['schemas']['Project'];

const PROJECT_ID = '55555555-5555-4555-8555-555555555555';
const OBJ_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
const CAT_STRATEGY = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
const CAT_OLD = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
const CAT_LOCAL = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd';

const objectives: RiskObjective[] = [
  { id: OBJ_ID, name: 'Leveringssikkerhed', description: 'Levér til tiden', scopeType: 'TENANT', scopeId: null, isActive: true, version: 4 },
  {
    id: 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee',
    name: 'Gammelt mål',
    description: null,
    scopeType: 'TENANT',
    scopeId: null,
    isActive: false,
    version: 2,
  },
];

const tenantCategories: RiskCategory[] = [
  { id: CAT_STRATEGY, name: 'Strategi', description: null, scopeType: 'TENANT', scopeId: null, isActive: true, version: 1 },
  { id: CAT_OLD, name: 'Udgået', description: null, scopeType: 'TENANT', scopeId: null, isActive: false, version: 3 },
];

const localCategory: RiskCategory = {
  id: CAT_LOCAL,
  name: 'Leverandør',
  description: null,
  scopeType: 'PROJECT',
  scopeId: PROJECT_ID,
  parentTenantCategoryId: CAT_STRATEGY,
  isActive: true,
  version: 7,
};

const project: Project = {
  id: PROJECT_ID,
  unitType: 'PROJECT',
  code: 'ERP-01',
  name: 'Nyt ERP',
  description: null,
  program: null,
  isActive: true,
  createdAt: '2026-12-12T00:00:00Z',
  version: 1,
};

function page<T>(items: T[]) {
  return () => json({ items, meta: { limit: 200, hasMore: false, nextCursor: null } });
}

const baseHandlers = {
  'GET /me': () => json(me()),
  [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
  'GET /programs': page([]),
  'GET /projects': page([project]),
  [`GET /tenants/${TENANT_A}/members`]: page([]),
  [`GET /tenants/${TENANT_A}/risk-objectives`]: page(objectives),
  [`GET /tenants/${TENANT_A}/risk-categories`]: page(tenantCategories),
  [`GET /units/PROJECT/${PROJECT_ID}/risk-categories`]: page([...tenantCategories, localCategory]),
};

beforeEach(() => sessionStorage.clear());

describe('UX-019 fælles Risk Objectives', () => {
  it('viser omfang og inaktiv-badge', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/admin/catalogs/objectives', { services });
    const row = (await screen.findByText('Gammelt mål')).closest('tr') as HTMLElement;
    expect(within(row).getByText('Fælles')).toBeInTheDocument();
    expect(within(row).getByText('Inaktiv')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Fælles Risk Objectives', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Standardrisikomatrice' })).toBeInTheDocument();
  });

  it('opretter med idempotency-nøgle og forklarer 409 ved dubletnavn', async () => {
    let calls = 0;
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`POST /tenants/${TENANT_A}/risk-objectives`]: () => {
        calls += 1;
        return calls === 1
          ? problem(409, 'CONFLICT')
          : json({ ...objectives[0], id: 'ffffffff-ffff-4fff-8fff-ffffffffffff', name: 'Kvalitet', version: 1 }, 201);
      },
    });
    renderRoute('/admin/catalogs/objectives', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Opret Risk Objective' }));
    const dialog = await screen.findByRole('dialog', { name: 'Opret Risk Objective' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));
    expect((await within(dialog).findAllByText(/Feltet skal udfyldes/)).length).toBeGreaterThan(0);
    expect(requests.some((r) => r.method === 'POST')).toBe(false);

    await userEvent.type(within(dialog).getByLabelText(/^Navn/), 'Leveringssikkerhed');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));
    expect(await within(dialog).findByText(/findes allerede en værdi med dette navn/)).toBeInTheDocument();

    const name = within(dialog).getByLabelText(/^Navn/);
    await userEvent.clear(name);
    await userEvent.type(name, 'Kvalitet');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));
    expect(await screen.findByText('»Kvalitet« er oprettet.')).toBeInTheDocument();
    const posts = requests.filter((r) => r.method === 'POST');
    // Samme brugerhandling (retry efter fejl) genbruger nøglen (05 §13.1).
    expect(posts[0]?.headers.get('Idempotency-Key')).toBe(posts[1]?.headers.get('Idempotency-Key'));
    expect(await posts[1]?.json()).toEqual({ name: 'Kvalitet', description: null });
  });

  it('deaktivering kræver bekræftelse, sender If-Match og viser 412 neutralt', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`PATCH /risk-objectives/${OBJ_ID}`]: () => problem(412, 'PRECONDITION_FAILED'),
    });
    renderRoute('/admin/catalogs/objectives', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Deaktivér Leveringssikkerhed' }));
    const dialog = await screen.findByRole('dialog', { name: 'Deaktivér værdi' });
    expect(within(dialog).getByText(/beholder værdien med mærket Inaktiv/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Deaktivér' }));
    expect(await within(dialog).findByRole('alert')).toBeInTheDocument();
    const patch = requests.find((r) => r.method === 'PATCH');
    expect(patch?.headers.get('If-Match')).toBe('"4"');
    expect(await patch?.json()).toEqual({ isActive: false });
  });

  it('ukendt katalogtype giver neutral 404', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/admin/catalogs/andet', { services });
    expect(await screen.findByRole('heading', { name: /ikke fundet/i })).toBeInTheDocument();
  });
});

describe('UX-020 risikokategorier i enhed', () => {
  it('fælles kategorier er read-only; lokale viser overordnet kategori og kan redigeres', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute(`/u/${PROJECT_ID}/settings/categories`, { services });
    const local = (await screen.findByText('Leverandør')).closest('tr') as HTMLElement;
    expect(within(local).getByText('Lokal')).toBeInTheDocument();
    expect(within(local).getByText('Strategi')).toBeInTheDocument();
    expect(within(local).getByRole('button', { name: 'Redigér Leverandør' })).toBeInTheDocument();
    const shared = screen.getByText('Udgået').closest('tr') as HTMLElement;
    expect(within(shared).getByText('Fælles')).toBeInTheDocument();
    expect(within(shared).queryByRole('button')).not.toBeInTheDocument();
    for (const link of ['Risk Objectives', 'Risikokategorier', 'Risikomatrice']) {
      expect(screen.getByRole('link', { name: link })).toBeInTheDocument();
    }
  });

  it('opretter lokal kategori med valgfri aktiv fælles overordnet kategori', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`POST /units/PROJECT/${PROJECT_ID}/risk-categories`]: () =>
        json({ ...localCategory, id: '99999999-9999-4999-8999-999999999999', name: 'Licenser', version: 1 }, 201),
    });
    renderRoute(`/u/${PROJECT_ID}/settings/categories`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Opret risikokategori' }));
    const dialog = await screen.findByRole('dialog', { name: 'Opret risikokategori' });
    const parent = within(dialog).getByRole('combobox', { name: /^Overordnet fælles kategori/ });
    expect(within(parent).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Ingen overordnet kategori',
      'Strategi',
    ]);
    await userEvent.type(within(dialog).getByLabelText(/^Navn/), 'Licenser');
    await userEvent.selectOptions(parent, CAT_STRATEGY);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const post = requests.find((r) => r.method === 'POST');
    expect(await post?.json()).toEqual({ name: 'Licenser', description: null, parentTenantCategoryId: CAT_STRATEGY });
  });
});
