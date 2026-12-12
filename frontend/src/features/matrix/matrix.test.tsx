import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import type { components } from '../../api/generated/schema';
import { FakeAuthService, json, makeServices, me, problem, TENANT_A, tenant } from '../../test/fakes';
import { renderRoute } from '../../test/render';

type MatrixVersion = components['schemas']['MatrixVersion'];
type RiskColor = components['schemas']['RiskColor'];
type Project = components['schemas']['Project'];

const PROJECT_ID = '55555555-5555-4555-8555-555555555555';
const ZONES: RiskColor[] = ['GREEN', 'YELLOW', 'ORANGE', 'RED'];

/** Farver vælges bevidst uafhængigt af score (fx P1×I1 = rød), så testen fanger scoreafledning. */
function colorOf(p: number, i: number): RiskColor {
  return ZONES[(p * 3 + i) % 4] as RiskColor;
}

function levels(da: string[], en: string[]) {
  return da.map((labelDa, index) => ({ value: index + 1, labelDa, labelEn: en[index] ?? labelDa }));
}

function matrix(overrides: Partial<MatrixVersion> = {}): MatrixVersion {
  const cells = [];
  for (let p = 1; p <= 5; p += 1) {
    for (let i = 1; i <= 5; i += 1) cells.push({ probability: p, impact: i, score: p * i, color: colorOf(p, i) });
  }
  return {
    id: '88888888-8888-4888-8888-888888888888',
    versionNumber: 3,
    scope: 'TENANT',
    probabilityLevels: levels(
      ['Sjælden', 'Usandsynlig', 'Mulig', 'Sandsynlig', 'Næsten sikker'],
      ['Rare', 'Unlikely', 'Possible', 'Likely', 'Almost certain'],
    ),
    impactLevels: levels(
      ['Ubetydelig', 'Mindre', 'Moderat', 'Betydelig', 'Katastrofal'],
      ['Negligible', 'Minor', 'Moderate', 'Major', 'Catastrophic'],
    ),
    cells,
    effectiveFrom: '2026-12-01T10:00:00Z',
    createdAt: '2026-12-01T10:00:00Z',
    createdBy: { id: '33333333-3333-4333-8333-333333333333', displayName: 'Ada Admin', email: null, isActive: true },
    ...overrides,
  };
}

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

const emptyPage = () => json({ items: [], meta: { limit: 200, hasMore: false, nextCursor: null } });

const baseHandlers = {
  'GET /me': () => json(me()),
  [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
  'GET /programs': emptyPage,
  'GET /projects': () => json({ items: [project], meta: { limit: 200, hasMore: false, nextCursor: null } }),
  [`GET /tenants/${TENANT_A}/members`]: emptyPage,
  [`GET /tenants/${TENANT_A}/matrix`]: () => json(matrix()),
};

beforeEach(() => sessionStorage.clear());

describe('UX-021 standardmatrix', () => {
  it('viser 5×5 med Probability 5 øverst, P×I, score og zone fra API-data', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/admin/matrix', { services });
    const grid = await screen.findByRole('table', { name: 'Standardrisikomatrice' });
    const rows = within(grid).getAllByRole('row');
    expect(rows).toHaveLength(6);
    expect(within(rows[1] as HTMLElement).getByRole('rowheader')).toHaveTextContent('5 Næsten sikker');
    expect(within(rows[5] as HTMLElement).getByRole('rowheader')).toHaveTextContent('1 Sjælden');
    expect(within(grid).getAllByRole('columnheader').map((h) => h.textContent)).toEqual([
      '1 Ubetydelig',
      '2 Mindre',
      '3 Moderat',
      '4 Betydelig',
      '5 Katastrofal',
    ]);
    for (let p = 1; p <= 5; p += 1) {
      for (let i = 1; i <= 5; i += 1) {
        const cell = screen.getByTestId(`cell-${p}-${i}`);
        const color = colorOf(p, i);
        expect(cell).toHaveClass(`zone--${color}`);
        expect(cell).toHaveTextContent(`P${p}×I${i}`);
        expect(cell).toHaveTextContent(`Score ${p * i}`);
        expect(cell).toHaveTextContent({ GREEN: 'Grøn', YELLOW: 'Gul', ORANGE: 'Orange', RED: 'Rød' }[color]);
      }
    }
    expect(screen.getByText('Version 3')).toBeInTheDocument();
    expect(screen.getByText(/af Ada Admin/)).toBeInTheDocument();
  });

  it('redigerer celle og label med tastatur, viser ændringer og publicerer ny version', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`POST /tenants/${TENANT_A}/matrix`]: () => json(matrix({ versionNumber: 4 }), 201),
    });
    renderRoute('/admin/matrix', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Redigér matrix' }));

    const select = screen.getByRole('combobox', { name: 'Farvezone for Probability 2, Impact 3' });
    expect(select).toHaveValue(colorOf(2, 3));
    await userEvent.selectOptions(select, 'GREEN');
    const impactPanel = screen.getByRole('region', { name: 'Impact-niveauer (1–5)' });
    const firstImpactEn = within(impactPanel).getAllByLabelText('Label (engelsk)')[0] as HTMLElement;
    await userEvent.clear(firstImpactEn);
    await userEvent.type(firstImpactEn, 'Insignificant');

    expect(screen.getByText('1 celler og 1 niveauer er ændret.')).toBeInTheDocument();
    expect(screen.getByText('Usandsynlig × Moderat: Gul → Grøn')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Publicér ny version' }));
    const dialog = await screen.findByRole('dialog', { name: 'Publicér ny matrixversion' });
    for (const text of [
      'Ændringen opretter en ny matrixversion.',
      'Aktuelle farver på risici genberegnes efter den nye version.',
      'Probability og Impact på risici ændres ikke.',
      'Historiske vurderinger beholder deres oprindelige matrixversion og farve.',
    ]) {
      expect(within(dialog).getByText(text)).toBeInTheDocument();
    }
    await userEvent.click(within(dialog).getByRole('button', { name: 'Publicér' }));

    expect(await screen.findByText('Den nye matrixversion er publiceret.')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST');
    expect(post?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    const body = (await post?.json()) as components['schemas']['MatrixVersionCreate'];
    expect(body.cells).toHaveLength(25);
    expect(body.cells.every((c) => !('score' in c))).toBe(true);
    expect(body.cells.find((c) => c.probability === 2 && c.impact === 3)?.color).toBe('GREEN');
    expect(body.impactLevels[0]?.labelEn).toBe('Insignificant');
  });

  it('tomme labels blokerer publicering', async () => {
    const { services } = makeServices(new FakeAuthService(), baseHandlers);
    renderRoute('/admin/matrix', { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Redigér matrix' }));
    const panel = screen.getByRole('region', { name: 'Probability-niveauer (1–5)' });
    await userEvent.clear(within(panel).getAllByLabelText('Label (dansk)')[0] as HTMLElement);
    expect(screen.getByRole('button', { name: 'Publicér ny version' })).toBeDisabled();
    expect(screen.getByText('Udfyld alle labels på dansk og engelsk før publicering.')).toBeInTheDocument();
  });
});

describe('UX-021 enhedsmatrix (flow 8.9)', () => {
  const unitPath = `/units/PROJECT/${PROJECT_ID}/matrix`;

  it('arvet standard er read-only og »Opret lokal kopi« sender kommandoen', async () => {
    let current = matrix({ inheritsTenantDefault: true });
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`GET ${unitPath}`]: () => json(current),
      [`POST ${unitPath}`]: () => {
        current = matrix({ scope: 'LOCAL', inheritsTenantDefault: false, versionNumber: 1 });
        return json(current, 201);
      },
    });
    renderRoute(`/u/${PROJECT_ID}/settings/matrix`, { services });
    expect(await screen.findByRole('heading', { name: 'Arver tenantstandard' })).toBeInTheDocument();
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Redigér matrix' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Opret lokal kopi' }));
    const dialog = await screen.findByRole('dialog', { name: 'Opret lokal kopi' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Opret lokal kopi' }));
    expect(await screen.findByRole('heading', { name: 'Bruger lokal matrix' })).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST');
    expect(await post?.json()).toEqual({ mode: 'CREATE_LOCAL_COPY', matrix: null });
    expect(screen.getByRole('button', { name: 'Vend tilbage til tenantstandard' })).toBeInTheDocument();
  });

  it('lokal matrix kan vende tilbage; 409 forklares', async () => {
    const { services, requests } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      [`GET ${unitPath}`]: () => json(matrix({ scope: 'LOCAL', inheritsTenantDefault: false })),
      [`POST ${unitPath}`]: () => problem(409, 'CONFLICT'),
    });
    renderRoute(`/u/${PROJECT_ID}/settings/matrix`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Vend tilbage til tenantstandard' }));
    const dialog = await screen.findByRole('dialog', { name: 'Vend tilbage til tenantstandard' });
    expect(within(dialog).getByText(/Lokale versioner bevares/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole('button', { name: 'Vend tilbage til tenantstandard' }));
    expect(await within(dialog).findByText('Enheden arver allerede tenantstandarden.')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST');
    expect(await post?.json()).toEqual({ mode: 'RETURN_TO_TENANT_DEFAULT' });
  });

  it('almindelig bruger ser matricen uden administrationshandlinger', async () => {
    const { services } = makeServices(new FakeAuthService(), {
      ...baseHandlers,
      'GET /me': () =>
        json(me({ tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'MEMBER', preferredLanguage: 'da' }] })),
      [`GET /tenants/${TENANT_A}/members`]: () => problem(403, 'FORBIDDEN'),
      [`GET ${unitPath}`]: () => json(matrix({ inheritsTenantDefault: true })),
    });
    renderRoute(`/u/${PROJECT_ID}/settings/matrix`, { services });
    expect(await screen.findByRole('table', { name: 'Risikomatrice' })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Opret lokal kopi' })).not.toBeInTheDocument());
  });
});
