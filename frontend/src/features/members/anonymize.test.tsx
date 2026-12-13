/**
 * Fase 12 – UX-018 anonymisering (anonymizeTenantUser; IAM-014, F4-06, F12-01/F12-02).
 * 05: »privileged anonymization action with irreversible-action warning«; backend leverer
 * den anonyme label, som derefter vises (05 §15).
 */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import type { components } from '../../api/generated/schema';
import { FakeAuthService, json, makeServices, me, problem, TENANT_A, tenant } from '../../test/fakes';
import { renderRoute } from '../../test/render';

type TenantMember = components['schemas']['TenantMember'];

const ADA = '33333333-3333-4333-8333-333333333333';
const BOB = '66666666-6666-4666-8666-666666666666';
const ANONYMIZE = `POST /tenants/${TENANT_A}/users/${BOB}/anonymize`;

const ada: TenantMember = {
  id: ADA,
  user: { id: ADA, displayName: 'Ada Admin', email: 'ada@example.test', isActive: true },
  role: 'TENANT_ADMIN',
  isActive: true,
  createdAt: '2026-12-12T00:00:00Z',
  version: 2,
};
const bob: TenantMember = {
  id: BOB,
  user: { id: BOB, displayName: 'Bob Bruger', email: 'bob@example.test', isActive: false },
  role: 'MEMBER',
  isActive: false,
  createdAt: '2026-12-12T00:00:00Z',
  version: 5,
};
const anonymizedBob: TenantMember = {
  ...bob,
  user: { id: BOB, displayName: 'Anonymiseret bruger 66666666', email: null, isActive: false },
  version: 6,
};

function setup(anonymizeResponse: () => Response = () => json({ success: true })) {
  let members = [ada, bob];
  return makeServices(new FakeAuthService(), {
    'GET /me': () => json(me()),
    [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
    'GET /programs': () => json({ items: [], meta: { limit: 200, hasMore: false, nextCursor: null } }),
    'GET /projects': () => json({ items: [], meta: { limit: 200, hasMore: false, nextCursor: null } }),
    [`GET /tenants/${TENANT_A}/members`]: () =>
      json({ items: members, meta: { limit: 200, hasMore: false, nextCursor: null } }),
    [ANONYMIZE]: () => {
      const response = anonymizeResponse();
      if (response.ok) members = [ada, anonymizedBob];
      return response;
    },
  });
}

async function openDialog() {
  await userEvent.click(await screen.findByRole('button', { name: 'Anonymisér Bob Bruger' }));
  return screen.findByRole('dialog', { name: 'Anonymisér bruger permanent' });
}

beforeEach(() => sessionStorage.clear());

describe('UX-018 anonymisering', () => {
  it('advarer om irreversibel handling og kræver begrundelse', async () => {
    const { services, requests } = setup();
    renderRoute('/admin/users', { services });
    const dialog = await openDialog();
    expect(within(dialog).getByText(/kan ikke fortrydes/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Bob Bruger/)).toBeInTheDocument();

    await userEvent.type(within(dialog).getByLabelText(/^Begrundelse/), '   ');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Anonymisér permanent' }));
    const summary = await within(dialog).findByRole('alert');
    expect(within(summary).getByRole('link', { name: /Begrundelse: Feltet skal udfyldes/ })).toBeInTheDocument();
    expect(requests.some((r) => r.method === 'POST')).toBe(false);
  });

  it('sender begrundelse med Idempotency-Key og viser backendens anonyme label bagefter', async () => {
    const { services, requests } = setup();
    renderRoute('/admin/users', { services });
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText(/^Begrundelse/), '  Slettebegæring 42 ');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Anonymisér permanent' }));

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const post = requests.find((r) => r.method === 'POST');
    expect(post && new URL(post.url).pathname).toBe(`/api/v1/tenants/${TENANT_A}/users/${BOB}/anonymize`);
    expect(post?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(post?.headers.get('X-Tenant-ID')).toBe(TENANT_A);
    expect(await post?.json()).toEqual({ reason: 'Slettebegæring 42' });

    expect(await screen.findByText('Anonymiseret bruger 66666666')).toBeInTheDocument();
    expect(screen.queryByText('bob@example.test')).not.toBeInTheDocument();
    expect(screen.getByText('Brugeren er anonymiseret.')).toBeInTheDocument();
  });

  it('viser konfliktbesked ved 409 (allerede anonymiseret eller sidste administrator)', async () => {
    const { services } = setup(() => problem(409, 'CONFLICT'));
    renderRoute('/admin/users', { services });
    const dialog = await openDialog();
    await userEvent.type(within(dialog).getByLabelText(/^Begrundelse/), 'GDPR');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Anonymisér permanent' }));
    expect(
      await within(dialog).findByText(/Brugeren kan ikke anonymiseres: profilen er allerede anonymiseret/),
    ).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Anonymisér bruger permanent' })).toBeInTheDocument();
  });

  it('kan annulleres uden kald', async () => {
    const { services, requests } = setup();
    renderRoute('/admin/users', { services });
    const dialog = await openDialog();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Annullér' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(requests.some((r) => r.method === 'POST')).toBe(false);
  });
});
