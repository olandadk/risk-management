import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import type { components } from '../../api/generated/schema';
import { FakeAuthService, json, makeServices, problem } from '../../test/fakes';
import { renderRoute } from '../../test/render';
import {
  action,
  ADA,
  assessment,
  baseHandlers,
  colorOf,
  MATRIX_ID,
  OTHER_PROJECT_ID,
  page,
  PROJECT_ID,
  rating,
  readyDraft,
  risk,
  RISK_ID,
} from '../../test/riskFixtures';
import { RATING_KINDS, toPartial, validateRatings } from './helpers';

type AssessmentDraft = components['schemas']['AssessmentDraft'];

const ZONE_DA = { GREEN: 'Grøn', YELLOW: 'Gul', ORANGE: 'Orange', RED: 'Rød' } as const;
const CURRENT = `GET /risks/${RISK_ID}/assessments/current`;
const DRAFTS = `/risks/${RISK_ID}/assessment-drafts`;
const ACTIONS = `GET /risks/${RISK_ID}/actions`;

function setup(handlers: Record<string, (request: Request) => Response | Promise<Response>>) {
  return makeServices(new FakeAuthService(), {
    ...baseHandlers,
    [`GET /risks/${RISK_ID}`]: () => json(risk()),
    [`GET ${DRAFTS}`]: () => problem(404, 'NOT_FOUND'),
    ...handlers,
  });
}

function draft(overrides: Partial<AssessmentDraft> = {}): AssessmentDraft {
  return {
    id: 'dddddddd-dddd-4ddd-8ddd-dddddddddddd',
    riskId: RISK_ID,
    unitId: PROJECT_ID,
    matrixVersionId: MATRIX_ID,
    version: 2,
    inherent: { probability: 2, impact: 5 },
    residual: null,
    target: null,
    updatedAt: '2026-12-12T10:00:00Z',
    updatedBy: { id: ADA, displayName: 'Ada Admin', email: null, isActive: true },
    ...overrides,
  };
}

async function pick(user: ReturnType<typeof userEvent.setup>, kind: string, axis: string, label: string) {
  const section = screen.getByRole('region', { name: kind });
  const group = within(section).getByRole('group', { name: new RegExp(axis) });
  await user.click(within(group).getByLabelText(label));
}

beforeEach(() => sessionStorage.clear());

describe('helpers', () => {
  it('kræver P, I og begrundelse for aktive typer; Target kun når den er slået til', () => {
    const empty = { probability: null, impact: null, rationale: '' };
    const values = { inherent: empty, residual: { probability: 1, impact: 2, rationale: 'x' }, target: empty };
    expect(Object.keys(validateRatings(values, false, 'req'))).toEqual(['inherent']);
    expect(Object.keys(validateRatings(values, true, 'req'))).toEqual(['inherent', 'target']);
    expect(RATING_KINDS).toEqual(['inherent', 'residual', 'target']);
  });

  it('toPartial udelader tomme felter og giver null for helt tom type (minProperties 1)', () => {
    expect(toPartial({ probability: null, impact: null, rationale: ' ' })).toBeNull();
    expect(toPartial({ probability: 3, impact: null, rationale: '' })).toEqual({ probability: 3 });
  });
});

describe('UX-009 vurdering', () => {
  it('viser aktuel vurdering med score, aktuel farvezone og »Ikke angivet« for Target', async () => {
    const { services } = setup({
      [CURRENT]: () =>
        json(assessment({ residual: rating(3, 2, { savedColor: 'RED', currentColor: 'YELLOW' }) })),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/assessment`, { services });
    const residual = await screen.findByRole('article', { name: 'Residual Risk' });
    expect(residual).toHaveTextContent('P3 × I2');
    expect(residual).toHaveTextContent('6');
    expect(within(residual).getByText('Gul')).toBeInTheDocument();
    expect(screen.getByRole('article', { name: 'Target Risk' })).toHaveTextContent('Ikke angivet');
    expect(screen.getByText(/Gældende matrix \(version 2\)/)).toBeInTheDocument();
  });

  it('beregner score live og slår farven op i matrixcellen; gemmer ny version og kasserer kladden', async () => {
    let saved: unknown = null;
    let draftDeleted = false;
    const { services, requests } = setup({
      [CURRENT]: () => problem(404, 'NOT_FOUND'),
      [`GET ${DRAFTS}`]: () => json(draft()),
      [`DELETE ${DRAFTS}`]: () => {
        draftDeleted = true;
        return json({ success: true });
      },
      [`POST /risks/${RISK_ID}/assessments`]: async (request) => {
        saved = await request.json();
        return json(assessment(), 201);
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/assessment`, { services });
    const user = userEvent.setup();
    expect(await screen.findByText('Risikoen er endnu ikke vurderet.')).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'Fortsæt kladde' }));

    // Kladdens værdier (P2 × I5) er indlæst; farven kommer fra cellen, ikke fra score 10.
    const inherent = screen.getByRole('region', { name: 'Inherent Risk' });
    expect(within(inherent).getByText('10')).toBeInTheDocument();
    expect(within(inherent).getByText(ZONE_DA[colorOf(2, 5)])).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Gem vurdering' }));
    expect(saved).toBeNull();
    expect(within(inherent).getAllByText('Feltet skal udfyldes.')).toHaveLength(1);

    await user.type(within(inherent).getByLabelText(/Begrundelse/), 'Høj afhængighed');
    await pick(user, 'Residual Risk', 'Sandsynlighed', '1 Sjælden');
    await pick(user, 'Residual Risk', 'Konsekvens', '4 Betydelig');
    const residual = screen.getByRole('region', { name: 'Residual Risk' });
    expect(within(residual).getByText('4')).toBeInTheDocument();
    expect(within(residual).getByText(ZONE_DA[colorOf(1, 4)])).toBeInTheDocument();
    await user.type(within(residual).getByLabelText(/Begrundelse/), 'Alternativ leverandør');

    await user.click(screen.getByRole('button', { name: 'Gem vurdering' }));
    await waitFor(() => expect(saved).not.toBeNull());
    expect(saved).toEqual({
      assessmentUnitType: 'PROJECT',
      assessmentUnitId: PROJECT_ID,
      inherent: { probability: 2, impact: 5, rationale: 'Høj afhængighed' },
      residual: { probability: 1, impact: 4, rationale: 'Alternativ leverandør' },
      target: null,
      targetActionIds: [],
    });
    const post = requests.find((r) => r.method === 'POST') as Request;
    expect(post.headers.get('Idempotency-Key')).toBeTruthy();
    await waitFor(() => expect(draftDeleted).toBe(true));
    const del = requests.find((r) => r.method === 'DELETE') as Request;
    expect(del.headers.get('If-Match')).toBe('"2"');
    expect(new URL(del.url).searchParams.get('unitId')).toBe(PROJECT_ID);
  });

  it('opretter kladde med If-Match * og viser konflikt ved 412', async () => {
    const { services, requests } = setup({
      [CURRENT]: () => json(assessment()),
      [`PUT ${DRAFTS}`]: () => problem(412, 'PRECONDITION_FAILED'),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/assessment`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Opret ny vurdering' }));
    // Formularen er initialiseret fra seneste gemte version (UX-009).
    expect(within(screen.getByRole('region', { name: 'Inherent Risk' })).getByText('16')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Gem kladde' }));
    expect(await screen.findByRole('button', { name: 'Genindlæs seneste version' })).toBeInTheDocument();
    const put = requests.find((r) => r.method === 'PUT') as Request;
    expect(put.headers.get('If-Match')).toBe('*');
    expect(await put.json()).toEqual({
      unitId: PROJECT_ID,
      matrixVersionId: MATRIX_ID,
      inherent: { probability: 4, impact: 4, rationale: 'Begrundelse 4×4' },
      residual: { probability: 3, impact: 2, rationale: 'Begrundelse 3×2' },
      target: null,
    });
  });

  it('Target Risk kræver eksplicit toggle og kan ikke gemmes uden handlinger (F6-13)', async () => {
    const { services } = setup({ [CURRENT]: () => json(assessment()), [ACTIONS]: () => page([]) });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/assessment`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Opret ny vurdering' }));
    expect(screen.queryByRole('region', { name: 'Target Risk' })).not.toBeInTheDocument();
    await user.click(screen.getByLabelText('Tilføj Target Risk'));
    expect(screen.getByRole('region', { name: 'Target Risk' })).toBeInTheDocument();
    expect(screen.getByText(/mindst én planlagt mitigerende handling/)).toBeInTheDocument();
    expect(await screen.findByText(/Der er ingen planlagte handlinger endnu/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Gem vurdering' })).toBeDisabled();
  });

  it('Target-handlingsvælger låser »Gem vurdering« op og sender valgte handlinger (F7-12, ophæver F6-18)', async () => {
    const common = action({ id: 'act-common', description: 'Alternativ leverandør' });
    const cancelled = action({ id: 'act-cancelled', description: 'Aflyst plan', status: 'CANCELLED' });
    const foreignLocal = action({
      id: 'act-foreign',
      description: 'Anden enheds lokale',
      scope: 'LOCAL',
      localUnitType: 'PROJECT',
      localUnitId: OTHER_PROJECT_ID,
    });
    let body: unknown = null;
    const { services } = setup({
      [CURRENT]: () => json(assessment()),
      [ACTIONS]: () => page([common, cancelled, foreignLocal]),
      [`POST /risks/${RISK_ID}/assessments`]: async (request) => {
        body = await request.json();
        return json(assessment({ id: 'v2', versionNumber: 2 }), 201);
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/assessment`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Opret ny vurdering' }));
    await user.click(screen.getByLabelText('Tilføj Target Risk'));
    const target = screen.getByRole('region', { name: 'Target Risk' });
    await pick(user, 'Target Risk', 'Sandsynlighed', '2 Usandsynlig');
    await pick(user, 'Target Risk', 'Konsekvens', '2 Mindre');
    await user.type(within(target).getByLabelText(/Begrundelse/), 'Efter handling');
    const choice = await screen.findByRole('checkbox', { name: /Alternativ leverandør/ });
    expect(screen.queryByRole('checkbox', { name: /Aflyst plan/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: /Anden enheds lokale/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Gem vurdering' })).toBeDisabled();
    await user.click(choice);
    expect(screen.getByRole('button', { name: 'Gem vurdering' })).toBeEnabled();
    await user.click(screen.getByRole('button', { name: 'Gem vurdering' }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({ targetActionIds: ['act-common'], target: { probability: 2, impact: 2 } });
  });

  it('skjuler ny vurdering i en anden enheds kontekst (skrivebeskyttet)', async () => {
    const { services } = setup({
      [`GET /risks/${RISK_ID}`]: () => json(readyDraft()),
      [CURRENT]: () => json(assessment()),
      [`GET /units/PROJECT/66666666-6666-4666-8666-666666666666/matrix`]: () => problem(404, 'NOT_FOUND'),
    });
    renderRoute(`/u/66666666-6666-4666-8666-666666666666/risks/${RISK_ID}/assessment`, { services });
    expect(await screen.findByRole('article', { name: 'Inherent Risk' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Opret ny vurdering' })).not.toBeInTheDocument();
  });
});

describe('UX-013 vurderingshistorik', () => {
  it('viser versioner nyeste først med gemt farve og mærket aktuel risikoappetit', async () => {
    const v2 = assessment({
      id: 'v2',
      versionNumber: 2,
      residual: rating(3, 2, { savedColor: 'RED', currentColor: 'GREEN' }),
    });
    const v1 = assessment({ id: 'v1', versionNumber: 1, savedAt: '2026-12-01T09:00:00Z' });
    const { services } = setup({ [`GET /risks/${RISK_ID}/assessments`]: () => page([v2, v1]) });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/history`, { services });
    const history = await screen.findByRole('region', { name: 'Vurderingshistorik' });
    const items = within(history).getAllByRole('listitem');
    expect(items[0]).toHaveTextContent('Version 2');
    expect(items[1]).toHaveTextContent('Version 1');
    const residual = within(items[0] as HTMLElement).getByRole('article', { name: 'Residual Risk' });
    expect(within(residual).getByText(/Ved gemning/)).toHaveTextContent('Rød');
    expect(within(residual).getByText(/Aktuel risikoappetit/)).toHaveTextContent('Grøn');
  });
});
