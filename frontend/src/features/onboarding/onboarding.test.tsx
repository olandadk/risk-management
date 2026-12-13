/**
 * Fase 11 – UX-022 Opsætningsguide (ONB-002–ONB-005, UX-A04, UX-A40; F11-01–F11-05),
 * `UnsavedChangesGuard` (05 §6.3, §11.2) og navigations-drawer (05 §11.4, §12).
 * Fake API følger 04 (`updateTenant`, `getTenantMatrix`, `createTenantMatrixVersion`,
 * katalogoperationer og `completeTenantOnboarding`).
 */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { FakeAuthService, json, makeServices, me, problem, tenant, TENANT_A } from '../../test/fakes';
import { renderRoute } from '../../test/render';
import { baseHandlers, matrix, page, PROJECT_ID } from '../../test/riskFixtures';
import { ONBOARDING_STEPS, stepIndex } from './api';

const COMPLETE = `POST /tenants/${TENANT_A}/onboarding/complete`;
type Handler = (request: Request) => Response | Promise<Response>;

function setup(handlers: Record<string, Handler> = {}) {
  let current = tenant(TENANT_A, 'Alpha A/S');
  let currentMatrix = matrix();
  return makeServices(new FakeAuthService(), {
    ...baseHandlers,
    [`GET /tenants/${TENANT_A}`]: () => json(current),
    [`PATCH /tenants/${TENANT_A}`]: async (request) => {
      const body = (await request.json()) as { name: string };
      current = { ...current, name: body.name, version: current.version + 1 };
      return json(current);
    },
    [`GET /tenants/${TENANT_A}/matrix`]: () => json(currentMatrix),
    // Publicering opretter en ny, uforanderlig version med nyt ID (MAT-020).
    [`POST /tenants/${TENANT_A}/matrix`]: async (request) => {
      const body = (await request.json()) as Pick<typeof currentMatrix, 'probabilityLevels' | 'impactLevels'>;
      currentMatrix = {
        ...currentMatrix,
        ...body,
        id: crypto.randomUUID(),
        versionNumber: currentMatrix.versionNumber + 1,
      };
      return json(currentMatrix, 201);
    },
    [`GET /tenants/${TENANT_A}/risk-categories`]: () =>
      page([{ id: 'c1', name: 'Økonomi', description: null, scopeType: 'TENANT', isActive: true, createdAt: '2026-12-01T00:00:00Z', version: 1 }]),
    [`GET /tenants/${TENANT_A}/risk-objectives`]: () => page([]),
    [COMPLETE]: () => json({ success: true }),
    ...handlers,
  });
}

const stepHeading = (text: RegExp | string) => screen.findByRole('heading', { level: 2, name: text });

beforeEach(() => sessionStorage.clear());

describe('trinparameter (F11-04)', () => {
  it.each([
    [null, 0],
    ['1', 0],
    ['4', 3],
    ['7', 6],
    ['8', 0],
    ['abc', 0],
    ['2.5', 0],
  ])('step=%s → indeks %i', (raw, expected) => {
    expect(stepIndex(raw)).toBe(expected);
  });

  it('følger rækkefølgen i 05 §7.22', () => {
    expect(ONBOARDING_STEPS).toEqual([
      'tenant',
      'probabilityLevels',
      'impactLevels',
      'colors',
      'categories',
      'objectives',
      'summary',
    ]);
  });
});

describe('UX-022 Opsætningsguide', () => {
  it('menupunktet vises kun for virksomhedsadministrator (05 §4.3 pkt. 7, UX-A04)', async () => {
    renderRoute('/onboarding', { services: setup().services });
    expect(await screen.findByRole('link', { name: 'Opsætningsguide' })).toHaveAttribute('href', '/onboarding');

    const member = setup({
      'GET /me': () => json(me({ tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'MEMBER', preferredLanguage: 'da' }] })),
    }).services;
    sessionStorage.clear();
    renderRoute('/onboarding', { services: member });
    expect(await screen.findAllByRole('heading', { name: 'Ingen adgang' })).not.toHaveLength(0);
  });

  it('viser fremdrift og gemmer tenantnavn med If-Match (trin 1)', async () => {
    const { services, requests } = setup();
    renderRoute('/onboarding', { services });
    expect(await screen.findByRole('heading', { level: 1, name: 'Opsætningsguide' })).toBeInTheDocument();
    expect(await stepHeading('Trin 1 af 7: Virksomhedsoplysninger')).toBeInTheDocument();
    const steps = within(screen.getByRole('navigation', { name: 'Guidens trin' })).getAllByRole('button');
    expect(steps).toHaveLength(7);
    expect(steps[0]).toHaveAttribute('aria-current', 'step');

    const name = await screen.findByLabelText(/Virksomhedens navn/);
    await userEvent.clear(name);
    await userEvent.type(name, 'Alpha Group A/S');
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));

    expect(await screen.findByText('Ændringen er gemt.')).toBeInTheDocument();
    const patch = requests.find((r) => r.method === 'PATCH') as Request;
    expect(patch.headers.get('If-Match')).toBe('"1"');
    expect(await patch.json()).toEqual({ name: 'Alpha Group A/S' });
  });

  it('tomt navn valideres, og 412 giver konfliktbesked med genindlæsning (05 §6.5)', async () => {
    const services = setup({ [`PATCH /tenants/${TENANT_A}`]: () => problem(412, 'PRECONDITION_FAILED') }).services;
    renderRoute('/onboarding', { services });
    const name = await screen.findByLabelText(/Virksomhedens navn/);
    await userEvent.clear(name);
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));
    expect(await screen.findByText('Feltet skal udfyldes.')).toBeInTheDocument();
    expect(name).toHaveAttribute('aria-invalid', 'true');

    await userEvent.type(name, 'Nyt navn');
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));
    expect(await screen.findByRole('button', { name: 'Genindlæs seneste version' })).toBeInTheDocument();
    expect(screen.getByText('Nyt navn', { selector: 'pre' })).toBeInTheDocument();
  });

  it('matrixtrin viser kun deres egen sektion og publicerer ny version (trin 2–4)', async () => {
    const { services, requests } = setup();
    renderRoute('/onboarding?step=2', { services });
    expect(await stepHeading('Trin 2 af 7: Probability-labels')).toBeInTheDocument();
    expect(await screen.findByRole('heading', { level: 3, name: 'Probability-niveauer (1–5)' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Impact-niveauer (1–5)' })).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: /Farvezone for/ })).not.toBeInTheDocument();

    const label = screen.getByLabelText('Label (engelsk)', { selector: '#probabilityLevels-1-labelEn' });
    await userEvent.clear(label);
    await userEvent.type(label, 'Rare');
    await userEvent.click(screen.getByRole('button', { name: 'Publicér ny version' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Publicér' }));
    expect(await screen.findByText('Den nye matrixversion er publiceret.')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST' && r.url.endsWith('/matrix')) as Request;
    expect(post.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    const body = (await post.json()) as { probabilityLevels: { labelEn: string }[]; cells: unknown[] };
    expect(body.probabilityLevels[0]?.labelEn).toBe('Rare');
    expect(body.cells).toHaveLength(25);

    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Næste' }));
    expect(await stepHeading('Trin 4 af 7: Matrixfarver')).toBeInTheDocument();
    expect(await screen.findAllByRole('combobox', { name: /Farvezone for/ })).toHaveLength(25);
    expect(screen.queryByLabelText('Label (dansk)', { selector: 'input' })).not.toBeInTheDocument();
  });

  it('katalogtrin genbruger katalogvisningen under trinoverskriften (trin 5–6)', async () => {
    renderRoute('/onboarding?step=5', { services: setup().services });
    expect(await stepHeading('Trin 5 af 7: Fælles risikokategorier')).toBeInTheDocument();
    expect(await screen.findByText('Økonomi')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Opret risikokategori' })).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);

    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));
    expect(await stepHeading('Trin 6 af 7: Fælles Risk Objectives')).toBeInTheDocument();
    expect(await screen.findByText('Ingen Risk Objectives endnu')).toBeInTheDocument();
  });

  it('opsummering afslutter guiden med completeTenantOnboarding (trin 7)', async () => {
    const { services, requests } = setup();
    renderRoute('/onboarding?step=7', { services });
    expect(await stepHeading('Trin 7 af 7: Opsummering')).toBeInTheDocument();
    expect(await screen.findByText('Alpha A/S', { selector: 'dd' })).toBeInTheDocument();
    expect(screen.getByText('1 aktiv')).toBeInTheDocument();
    expect(screen.getByText('0 aktive')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Afslut guide' }));
    expect(await screen.findByText('Opsætningsguiden er afsluttet.')).toBeInTheDocument();
    const post = requests.find((r) => r.url.endsWith('/onboarding/complete')) as Request;
    expect(await post.json()).toEqual({ skipped: false });
    expect(post.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(post.headers.get('X-Tenant-ID')).toBe(TENANT_A);
    await waitFor(() => expect(screen.queryByRole('heading', { level: 1, name: 'Opsætningsguide' })).not.toBeInTheDocument());
  });

  it('kan springes over fra ethvert trin og genåbnes fra menuen (ONB-003/004, UX-A40)', async () => {
    const { services, requests } = setup();
    renderRoute('/onboarding?step=3', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Spring guiden over' }));
    expect(await screen.findByText(/Opsætningsguiden er sprunget over/)).toBeInTheDocument();
    const post = requests.find((r) => r.url.endsWith('/onboarding/complete')) as Request;
    expect(await post.json()).toEqual({ skipped: true });

    await userEvent.click(await screen.findByRole('link', { name: 'Opsætningsguide' }));
    expect(await stepHeading('Trin 1 af 7: Virksomhedsoplysninger')).toBeInTheDocument();
  });

  it('afvist afslutning viser fejl og bliver på siden', async () => {
    const services = setup({ [COMPLETE]: () => problem(403, 'FORBIDDEN') }).services;
    renderRoute('/onboarding?step=7', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Afslut guide' }));
    expect(await screen.findByText('Du har ikke adgang til at udføre denne handling.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Opsætningsguide' })).toBeInTheDocument();
  });

  it('flytter fokus til trinoverskriften ved trinskift og kan betjenes med tastatur (05 §12)', async () => {
    renderRoute('/onboarding', { services: setup().services });
    await stepHeading(/Trin 1 af 7/);
    const steps = within(screen.getByRole('navigation', { name: 'Guidens trin' })).getAllByRole('button');
    (steps[5] as HTMLElement).focus();
    await userEvent.keyboard('{Enter}');
    const heading = await stepHeading('Trin 6 af 7: Fælles Risk Objectives');
    await waitFor(() => expect(heading).toHaveFocus());
  });
});

describe('UnsavedChangesGuard (05 §6.3)', () => {
  it('advarer ved navigation væk fra ikke-gemte ændringer', async () => {
    renderRoute('/onboarding', { services: setup().services });
    const name = await screen.findByLabelText(/Virksomhedens navn/);
    await userEvent.type(name, ' Group');
    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));

    const dialog = await screen.findByRole('dialog', { name: 'Ændringer er ikke gemt' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Bliv på siden' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Virksomhedens navn/)).toHaveValue('Alpha A/S Group');

    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));
    await userEvent.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: 'Forlad uden at gemme' }),
    );
    expect(await stepHeading('Trin 2 af 7: Probability-labels')).toBeInTheDocument();
  });

  it('advarer ikke efter gemning', async () => {
    renderRoute('/onboarding', { services: setup().services });
    const name = await screen.findByLabelText(/Virksomhedens navn/);
    await userEvent.type(name, ' Group');
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));
    await screen.findByText('Ændringen er gemt.');
    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));
    expect(await stepHeading(/Trin 2 af 7/)).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('beskytter også opret kladde (UX-007)', async () => {
    renderRoute(`/u/${PROJECT_ID}/risks/new`, { services: setup().services });
    await userEvent.type(await screen.findByLabelText(/Titel/), 'Halvfærdig');
    await userEvent.click(screen.getByRole('link', { name: 'Annullér' }));
    expect(await screen.findByRole('dialog', { name: 'Ændringer er ikke gemt' })).toBeInTheDocument();
  });
});

describe('tilbud ved første login (ONB-002, F11-01)', () => {
  const pending = (handlers: Record<string, Handler> = {}) =>
    setup({
      [`GET /tenants/${TENANT_A}`]: () => json({ ...tenant(TENANT_A, 'Alpha A/S'), onboardingCompletedAt: null }),
      ...handlers,
    });

  it('tilbydes virksomhedsadministrator, når onboardingCompletedAt er null', async () => {
    renderRoute(`/u/${PROJECT_ID}/dashboard`, { services: pending().services });
    const offer = await screen.findByRole('region', { name: 'Kom godt i gang med opsætningsguiden' });
    expect(within(offer).getByRole('link', { name: 'Start opsætningsguiden' })).toHaveAttribute('href', '/onboarding');

    await userEvent.click(within(offer).getByRole('link', { name: 'Start opsætningsguiden' }));
    expect(await stepHeading('Trin 1 af 7: Virksomhedsoplysninger')).toBeInTheDocument();
    // Ikke dobbelt på selve guiden.
    expect(screen.queryByRole('region', { name: 'Kom godt i gang med opsætningsguiden' })).not.toBeInTheDocument();
  });

  it('»Spring guiden over« kalder completeTenantOnboarding og skjuler tilbuddet', async () => {
    let completedAt: string | null = null;
    const { services, requests } = pending({
      [`GET /tenants/${TENANT_A}`]: () =>
        json({ ...tenant(TENANT_A, 'Alpha A/S'), onboardingCompletedAt: completedAt }),
      [COMPLETE]: () => {
        completedAt = '2026-12-13T10:00:00Z';
        return json({ success: true });
      },
    });
    renderRoute('/select-unit', { services });
    const offer = await screen.findByRole('region', { name: 'Kom godt i gang med opsætningsguiden' });
    await userEvent.click(within(offer).getByRole('button', { name: 'Spring guiden over' }));
    expect(await screen.findByText(/Opsætningsguiden er sprunget over/)).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('region', { name: 'Kom godt i gang med opsætningsguiden' })).not.toBeInTheDocument(),
    );
    const post = requests.find((r) => r.url.endsWith('/onboarding/complete')) as Request;
    expect(await post.json()).toEqual({ skipped: true });
    expect(post.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('tilbydes ikke, når guiden er afsluttet, eller for almindelige medlemmer', async () => {
    renderRoute(`/u/${PROJECT_ID}/dashboard`, {
      services: setup({
        [`GET /tenants/${TENANT_A}`]: () =>
          json({ ...tenant(TENANT_A, 'Alpha A/S'), onboardingCompletedAt: '2026-12-13T10:00:00Z' }),
      }).services,
    });
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(screen.queryByText('Kom godt i gang med opsætningsguiden')).not.toBeInTheDocument();
  });

  it('tilbydes ikke et medlem, selv om guiden ikke er afsluttet', async () => {
    const { services, requests } = pending({
      'GET /me': () => json(me({ tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'MEMBER', preferredLanguage: 'da' }] })),
    });
    renderRoute('/select-unit', { services });
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument();
    await waitFor(() => expect(requests.some((r) => r.url.endsWith(`/tenants/${TENANT_A}`))).toBe(true));
    expect(screen.queryByText('Kom godt i gang med opsætningsguiden')).not.toBeInTheDocument();
  });
});

describe('navigations-drawer (05 §11.4)', () => {
  it('knappen angiver aria-expanded, Escape lukker og returnerer fokus, navigation lukker', async () => {
    renderRoute('/onboarding', { services: setup().services });
    const toggle = await screen.findByRole('button', { name: 'Vis menu' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(toggle).toHaveAttribute('aria-controls', 'app-sidenav');

    await userEvent.click(toggle);
    const open = screen.getByRole('button', { name: 'Skjul menu' });
    expect(open).toHaveAttribute('aria-expanded', 'true');
    const nav = screen.getByRole('navigation', { name: 'Hovednavigation' });
    expect(nav).toHaveClass('is-open');

    within(nav).getByRole('link', { name: 'Auditlog' }).focus();
    await userEvent.keyboard('{Escape}');
    expect(nav).not.toHaveClass('is-open');
    expect(screen.getByRole('button', { name: 'Vis menu' })).toHaveFocus();

    await userEvent.click(screen.getByRole('button', { name: 'Vis menu' }));
    await userEvent.click(within(nav).getByRole('link', { name: 'Brugere og roller' }));
    await waitFor(() => expect(nav).not.toHaveClass('is-open'));
    expect(screen.getByRole('button', { name: 'Vis menu' })).toHaveAttribute('aria-expanded', 'false');
  });
});
