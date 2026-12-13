/**
 * Fase 8 (UX-004, UX-024, UX-013 Auditspor). Fake API følger 04-schemaerne; alle tal kommer
 * fra API'et, og UI'et tæller ikke risici selv (F8-02).
 */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { FakeAuthService, json, makeServices, me, problem, TENANT_A } from '../../test/fakes';
import { renderRoute } from '../../test/render';
import { action, ADA, baseHandlers, page, PROJECT_ID, risk, RISK_ID } from '../../test/riskFixtures';
import { dayAfter, dayStart } from '../audit/api';
import {
  activeRiskCount,
  markersByCell,
  type DashboardMatrix,
  type DashboardSummary,
  type MatrixRiskMarker,
} from './api';

const BASE = `/units/PROJECT/${PROJECT_ID}/dashboard`;
const unitRef = { id: PROJECT_ID, unitType: 'PROJECT' as const, code: 'ERP', name: 'Nyt ERP' };
const ADA_USER = { id: ADA, displayName: 'Ada Admin', email: null, isActive: true };

function summary(overrides: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    unit: unitRef,
    riskType: 'RESIDUAL',
    colorDistribution: [
      { color: 'GREEN', count: 1 },
      { color: 'YELLOW', count: 0 },
      { color: 'ORANGE', count: 0 },
      { color: 'RED', count: 4 },
    ],
    riskStatusDistribution: [
      { status: 'OPEN', count: 3 },
      { status: 'MITIGATING', count: 1 },
      { status: 'ACCEPTED', count: 1 },
      { status: 'CLOSED', count: 2 },
    ],
    actionStatusDistribution: [
      { status: 'NOT_STARTED', count: 1 },
      { status: 'IN_PROGRESS', count: 1 },
      { status: 'COMPLETED', count: 0 },
      { status: 'CANCELLED', count: 0 },
    ],
    overdueActions: 1,
    upcomingActions: 1,
    overdueReviews: 2,
    upcomingReviews: 0,
    ...overrides,
  };
}

function marker(code: string, p: number, i: number, overrides: Partial<MatrixRiskMarker> = {}): MatrixRiskMarker {
  const n = code.replace(/\D/g, '').padStart(12, '0');
  return {
    riskId: `00000000-0000-4000-8000-${n}`,
    riskCode: code,
    title: `Titel ${code}`,
    probability: p,
    impact: i,
    color: 'RED',
    ...overrides,
  };
}

function dashMatrix(riskType: DashboardMatrix['riskType'], risks: MatrixRiskMarker[]): DashboardMatrix {
  return { riskType, matrixVersionId: '88888888-8888-4888-8888-888888888888', risks };
}

function setup(handlers: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
  return makeServices(new FakeAuthService(), {
    ...baseHandlers,
    [`GET ${BASE}/summary`]: (request) =>
      json(summary({ riskType: (new URL(request.url).searchParams.get('riskType') ?? 'RESIDUAL') as 'RESIDUAL' })),
    [`GET ${BASE}/matrix`]: (request) => {
      const type = new URL(request.url).searchParams.get('riskType') as DashboardMatrix['riskType'];
      return json(
        dashMatrix(
          type,
          type === 'TARGET'
            ? [marker('R-0001', 1, 1, { color: 'GREEN' })]
            : [
                marker('R-0001', 5, 5),
                marker('R-0002', 4, 4),
                marker('R-0003', 4, 4),
                marker('R-0004', 4, 4),
                marker('R-0005', 4, 4),
              ],
        ),
      );
    },
    [`GET ${BASE}/actions-due`]: () =>
      json({
        items: [
          {
            id: action().id,
            riskId: RISK_ID,
            riskCode: 'R-0001',
            description: 'Forsinket plan',
            status: 'IN_PROGRESS',
            deadline: '2026-01-01',
            isOverdue: true,
            responsible: ADA_USER,
          },
          {
            id: 'aaaaaaaa-0000-4000-8000-000000000002',
            riskId: RISK_ID,
            riskCode: 'R-0001',
            description: 'Fremtidig plan',
            status: 'NOT_STARTED',
            deadline: '2030-01-01',
            isOverdue: false,
            responsible: null,
          },
        ],
      }),
    [`GET ${BASE}/reviews-due`]: () =>
      json({
        items: [
          {
            riskId: RISK_ID,
            riskCode: 'R-0001',
            title: 'Leverandørsvigt',
            nextReviewDate: '2026-01-01',
            isOverdue: true,
            lastAssessedAt: '2025-12-01T10:00:00Z',
          },
        ],
      }),
    ...handlers,
  });
}

beforeEach(() => sessionStorage.clear());

describe('helpers', () => {
  it('grupperer markører pr. celle i API-rækkefølge (DSH-007)', () => {
    const cells = markersByCell([marker('R-0001', 4, 4), marker('R-0002', 4, 4), marker('R-0003', 1, 2)]);
    expect(cells.get('4-4')?.map((m) => m.riskCode)).toEqual(['R-0001', 'R-0002']);
    expect(cells.get('1-2')).toHaveLength(1);
    expect(cells.get('5-5')).toBeUndefined();
  });

  it('aktive risici er statusfordelingen uden Closed (DSH-011)', () => {
    expect(activeRiskCount(summary())).toBe(5);
  });

  it('omsætter datofiltre til inklusiv fra og eksklusiv til (F8-08)', () => {
    expect(dayStart('2026-12-01')).toBe('2026-12-01T00:00:00Z');
    expect(dayAfter('2026-12-31')).toBe('2027-01-01T00:00:00.000Z');
  });
});

describe('DashboardPage (UX-004)', () => {
  it('viser KPI-kort, matrix med Risk ID-links og fordelinger fra API’et', async () => {
    const { services, requests } = setup();
    renderRoute(`/u/${PROJECT_ID}/dashboard`, { services });

    const kpis = await screen.findByRole('list', { name: 'Nøgletal' });
    const kpi = (label: string) => within(kpis).getByText(label).closest('li') as HTMLElement;
    expect(within(kpi('Aktive risici')).getByText('5')).toBeInTheDocument();
    expect(within(kpi('Røde aktive risici (Residual)')).getByText('4')).toBeInTheDocument();
    expect(within(kpi('Overskredne revurderinger')).getByText('2')).toBeInTheDocument();
    expect(within(kpi('Overskredne handlinger')).getByText('1')).toBeInTheDocument();

    const link = await screen.findByRole('link', { name: 'R-0001' });
    expect(link).toHaveAttribute('href', expect.stringContaining('/u/55555555-5555-4555-8555-555555555555/risks/'));
    // Lukkede risici vises i statusfordelingen (DSH-011).
    expect(screen.getByRole('heading', { name: 'Risikostatus (inkl. lukkede)' })).toBeInTheDocument();
    const summaryCall = requests.find((r) => r.url.includes('/dashboard/summary'));
    expect(new URL(summaryCall?.url ?? 'http://x').searchParams.get('riskType')).toBe('RESIDUAL');
  });

  it('viser antal og liste, når en celle har mange risici (DSH-009)', async () => {
    const { services } = setup();
    renderRoute(`/u/${PROJECT_ID}/dashboard`, { services });
    await userEvent.click(await screen.findByRole('button', { name: '4 risici' }));
    const dialog = await screen.findByRole('dialog', { name: 'Risici i P4×I4' });
    expect(within(dialog).getAllByRole('link')).toHaveLength(4);
    expect(within(dialog).getByRole('link', { name: /R-0005/ })).toBeInTheDocument();
  });

  it('skifter vurderingstype og viser Target-note (DSH-004–DSH-006)', async () => {
    const { services, requests } = setup();
    renderRoute(`/u/${PROJECT_ID}/dashboard`, { services });
    await userEvent.click(await screen.findByRole('radio', { name: 'Target' }));
    expect(await screen.findByText(/udelader risici, der ikke har en Target Risk-vurdering/)).toBeInTheDocument();
    await waitFor(() =>
      expect(requests.some((r) => r.url.includes('/dashboard/matrix') && r.url.includes('riskType=TARGET'))).toBe(true),
    );
    expect(await screen.findByText('Røde aktive risici (Target)')).toBeInTheDocument();
  });

  it('lister forfald med overskredne markeret og links til risiko/handlinger (ACT-007, FOL-003)', async () => {
    const { services } = setup();
    renderRoute(`/u/${PROJECT_ID}/dashboard`, { services });
    const actions = (await screen.findByRole('heading', { name: 'Handlingsdeadlines' })).closest('section') as HTMLElement;
    const late = (await within(actions).findByText('Forsinket plan')).closest('li') as HTMLElement;
    expect(within(late).getByText('Overskredet')).toBeInTheDocument();
    expect(within(late).getByRole('link')).toHaveAttribute('href', `/u/${PROJECT_ID}/risks/${RISK_ID}/actions`);
    const future = within(actions).getByText('Fremtidig plan').closest('li') as HTMLElement;
    expect(within(future).queryByText('Overskredet')).not.toBeInTheDocument();

    const reviews = screen.getByRole('heading', { name: 'Revurderinger' }).closest('section') as HTMLElement;
    const item = (await within(reviews).findByText(/Leverandørsvigt/)).closest('li') as HTMLElement;
    expect(within(item).getByText('Overskredet')).toBeInTheDocument();
  });

  it('viser neutral fejl, når enheden ikke er synlig (F8-01)', async () => {
    const { services } = setup({ [`GET ${BASE}/summary`]: () => problem(404, 'NOT_FOUND') });
    renderRoute(`/u/${PROJECT_ID}/dashboard`, { services });
    expect(await screen.findByRole('heading', { name: 'Siden blev ikke fundet' })).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Nøgletal' })).not.toBeInTheDocument();
  });
});

const AUDIT = `/tenants/${TENANT_A}/audit-events`;
const auditEvent = {
  id: '42',
  actor: ADA_USER,
  action: 'risk.activated',
  objectType: 'risk',
  objectId: RISK_ID,
  before: { status: 'draft' },
  after: { status: 'open', accessToken: '***' },
  occurredAt: '2026-12-12T10:00:00Z',
  correlationId: 'trace-abc',
  unitId: PROJECT_ID,
};

describe('AuditLogPage (UX-024)', () => {
  it('viser read-only tabel, detaljer og sender filtre til API’et', async () => {
    const { services, requests } = setup({
      [`GET ${AUDIT}`]: () => json({ items: [auditEvent], meta: { hasMore: false, nextCursor: null } }),
    });
    renderRoute('/admin/audit', { services });
    const row = (await screen.findByText('risk.activated')).closest('tr') as HTMLElement;
    expect(within(row).getByText('Ada Admin')).toBeInTheDocument();
    expect(within(row).getByText('ERP · Nyt ERP')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /slet|redigér/i })).not.toBeInTheDocument();

    await userEvent.click(within(row).getByRole('button', { name: /Detaljer/ }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('trace-abc')).toBeInTheDocument();
    expect(within(dialog).getByText(/"accessToken": "\*\*\*"/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Luk' }));

    await userEvent.type(screen.getByLabelText('Objekttype'), 'risk');
    await userEvent.type(screen.getByLabelText('Fra dato'), '2026-12-01');
    await userEvent.type(screen.getByLabelText('Til og med dato'), '2026-12-31');
    await userEvent.click(screen.getByRole('button', { name: 'Filtrér' }));
    await waitFor(() => {
      const last = new URL(requests.filter((r) => r.url.includes('/audit-events')).at(-1)?.url ?? 'http://x');
      expect(last.searchParams.get('objectType')).toBe('risk');
      expect(last.searchParams.get('from')).toBe('2026-12-01T00:00:00Z');
      expect(last.searchParams.get('to')).toBe('2027-01-01T00:00:00.000Z');
    });
  });

  it('afviser ugyldigt objekt-ID uden kald', async () => {
    const { services, requests } = setup({
      [`GET ${AUDIT}`]: () => json({ items: [], meta: { hasMore: false, nextCursor: null } }),
    });
    renderRoute('/admin/audit', { services });
    await screen.findByText('Ingen auditposter');
    const before = requests.length;
    await userEvent.type(screen.getByLabelText('Objekt-ID'), 'abc');
    await userEvent.click(screen.getByRole('button', { name: 'Filtrér' }));
    expect(await screen.findByText('Angiv et gyldigt objekt-ID (UUID).')).toBeInTheDocument();
    expect(requests.length).toBe(before);
  });

  it('er ikke tilgængelig for almindelige medlemmer', async () => {
    const { services, requests } = setup({
      'GET /me': () =>
        json(me({ tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'MEMBER', preferredLanguage: 'da' }] })),
    });
    renderRoute('/admin/audit', { services });
    await waitFor(() => expect(screen.queryByText('Auditlog', { selector: 'h1' })).not.toBeInTheDocument());
    expect(requests.some((r) => r.url.includes('/audit-events'))).toBe(false);
    expect(screen.queryByRole('link', { name: 'Auditlog' })).not.toBeInTheDocument();
  });

  it('viser auditspor under Historik for virksomhedsadministrator (F8-10)', async () => {
    const { services, requests } = setup({
      [`GET /risks/${RISK_ID}`]: () => json(risk({ status: 'OPEN', isDraft: false })),
      [`GET /risks/${RISK_ID}/assessments`]: () => page([]),
      [`GET /risks/${RISK_ID}/follow-ups`]: () => page([]),
      [`GET /risks/${RISK_ID}/assessment-drafts`]: () => problem(404, 'NOT_FOUND'),
      [`GET ${AUDIT}`]: () => json({ items: [auditEvent], meta: { hasMore: false, nextCursor: null } }),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/history`, { services });
    expect(await screen.findByRole('heading', { name: 'Auditspor' })).toBeInTheDocument();
    await screen.findByText('risk.activated');
    const call = new URL(requests.find((r) => r.url.includes('/audit-events'))?.url ?? 'http://x');
    expect(call.searchParams.get('objectType')).toBe('risk');
    expect(call.searchParams.get('objectId')).toBe(RISK_ID);
  });
});
