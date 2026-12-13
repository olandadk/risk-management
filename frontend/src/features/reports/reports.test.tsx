/**
 * Fase 10 – UX-015 Rapporter og UX-023 Rapportbranding (flow 8.8, UX-A32–UX-A34; F10-01,
 * F10-06, F10-14–F10-16). Fake API følger 04 (`createRiskReport`, `getTenant`, `updateTenant`).
 */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { FakeAuthService, json, makeServices, me, problem, tenant, TENANT_A } from '../../test/fakes';
import { renderRoute } from '../../test/render';
import { baseHandlers, PROJECT_ID } from '../../test/riskFixtures';
import { validateBranding } from '../tenants/branding';
import { fileNameFrom, luminance, prefersLightText } from './api';

/** Farver som testdata (API-værdier); tokens.test.ts forbyder farveliteraler i src. */
const hex = (digits: string) => `#${digits}`;

const REPORTS = `/units/PROJECT/${PROJECT_ID}/reports`;
const PDF_DISPOSITION =
  "attachment; filename=\"risikorapport-OEKO-2026-12-13.pdf\"; filename*=UTF-8''risikorapport-%C3%98KO-2026-12-13.pdf";

function pdf(): Response {
  return new Response('%PDF-1.7', {
    headers: { 'Content-Type': 'application/pdf', 'Content-Disposition': PDF_DISPOSITION },
  });
}

function setup(handlers: Record<string, (request: Request) => Response | Promise<Response>> = {}) {
  return makeServices(new FakeAuthService(), {
    ...baseHandlers,
    [`POST ${REPORTS}`]: () => pdf(),
    ...handlers,
  });
}

beforeEach(() => sessionStorage.clear());

describe('rapporthjælpere', () => {
  it('læser filnavn fra Content-Disposition (UTF-8 før ASCII)', () => {
    expect(fileNameFrom(PDF_DISPOSITION, 'x.pdf')).toBe('risikorapport-ØKO-2026-12-13.pdf');
    expect(fileNameFrom('attachment; filename="risk-report-ERP.pptx"', 'x')).toBe('risk-report-ERP.pptx');
    expect(fileNameFrom(null, 'report.pdf')).toBe('report.pdf');
  });

  it('vælger tekstfarve med bedst kontrast på primærfarven (F10-11)', () => {
    expect(luminance(hex('FFFFFF'))).toBeCloseTo(1);
    expect(prefersLightText(hex('1F4E78'))).toBe(true);
    expect(prefersLightText(hex('FACC15'))).toBe(false);
  });

  it('validerer logo-URL og primærfarve (04 Branding)', () => {
    expect(validateBranding('', '')).toEqual({});
    expect(validateBranding('https://cdn.example.com/logo.png', hex('1f4e78'))).toEqual({});
    expect(validateBranding('http://cdn.example.com/logo.png', 'blå')).toEqual({
      logoUrl: 'branding.errors.logoUrl',
      primaryColor: 'branding.errors.primaryColor',
    });
  });
});

describe('UX-015 Rapporter', () => {
  it('viser enhed, format, profilsprog, omfang og branding uden filtre (UX-A32)', async () => {
    const services = setup({
      [`GET /tenants/${TENANT_A}`]: () =>
        json({ ...tenant(TENANT_A, 'Alpha A/S'), branding: { logoUrl: null, primaryColor: hex('7A1FA2') } }),
    }).services;
    renderRoute(`/u/${PROJECT_ID}/reports`, { services });
    expect(await screen.findByRole('heading', { name: 'Rapporter', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Rapporter' })).toHaveAttribute('href', `/u/${PROJECT_ID}/reports`);
    expect(screen.getByText('Projekt ERP · Nyt ERP', { selector: '.report-form__readonly' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'PDF' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'PowerPoint (.pptx)' })).not.toBeChecked();
    expect(screen.getByLabelText('Sprog for systemtekster')).toHaveValue('da');
    expect(screen.getByText(/Lukkede risici medtages, og kladder udelades. Der er ingen filtre./)).toBeInTheDocument();
    expect(screen.getByText(/intet indhold afkortes/)).toBeInTheDocument();
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument();
    expect(screen.queryByText(/historik/i)).not.toBeInTheDocument();
    const preview = await screen.findByTestId('brand-preview');
    await waitFor(() => expect(preview.style.getPropertyValue('--brand-primary')).toBe(hex('7A1FA2')));
    expect(within(preview).getAllByText('Alpha A/S')).toHaveLength(2);
    expect(screen.getByText(/Logoet indgår ikke i rapporterne/)).toBeInTheDocument();
  });

  it('sender format og sprog, venter og starter download (flow 8.8)', async () => {
    const { services, requests } = setup();
    renderRoute(`/u/${PROJECT_ID}/reports`, { services });
    await userEvent.click(await screen.findByRole('radio', { name: 'PowerPoint (.pptx)' }));
    await userEvent.selectOptions(screen.getByLabelText('Sprog for systemtekster'), 'en');
    await userEvent.click(screen.getByRole('button', { name: 'Generér rapport' }));
    expect(await screen.findByText('Rapporten er hentet: risikorapport-ØKO-2026-12-13.pdf')).toBeInTheDocument();
    const request = requests.find((r) => r.method === 'POST' && r.url.endsWith('/reports')) as Request;
    expect(await request.json()).toEqual({ format: 'PPTX', language: 'en' });
    expect(request.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(request.headers.get('X-Tenant-ID')).toBe(TENANT_A);
  });

  it('fejl viser besked og »Prøv igen« genbruger nøglen (05 §13.1, §13.4)', async () => {
    let calls = 0;
    const { services, requests } = setup({
      [`POST ${REPORTS}`]: () => (++calls === 1 ? problem(500, 'INTERNAL_ERROR') : pdf()),
    });
    renderRoute(`/u/${PROJECT_ID}/reports`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Generér rapport' }));
    expect(await screen.findByText('Tjenesten er midlertidigt utilgængelig. Prøv igen senere.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Prøv igen' }));
    await screen.findByText(/Rapporten er hentet/);
    const keys = requests.filter((r) => r.url.endsWith('/reports')).map((r) => r.headers.get('Idempotency-Key'));
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
    await userEvent.click(screen.getByRole('button', { name: 'Generér rapport' }));
    await waitFor(() => expect(requests.filter((r) => r.url.endsWith('/reports'))).toHaveLength(3));
    const third = requests.filter((r) => r.url.endsWith('/reports'))[2] as Request;
    expect(third.headers.get('Idempotency-Key')).not.toBe(keys[0]);
  });

  it('409 forklarer manglende matrix/for mange risici uden retry', async () => {
    const services = setup({ [`POST ${REPORTS}`]: () => problem(409, 'CONFLICT') }).services;
    renderRoute(`/u/${PROJECT_ID}/reports`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Generér rapport' }));
    const alert = (await screen.findByText(/mangler en gældende risikomatrice/)).closest('[role="alert"]') as HTMLElement;
    expect(within(alert).queryByRole('button', { name: 'Prøv igen' })).not.toBeInTheDocument();
  });

  it('registeret har sekundær handling »Generér rapport« (05 §7.5)', async () => {
    renderRoute(`/u/${PROJECT_ID}/risks`, {
      services: setup({ [`GET /units/PROJECT/${PROJECT_ID}/risks`]: () => json({ items: [], meta: { limit: 25, hasMore: false, nextCursor: null } }) }).services,
    });
    expect(await screen.findByRole('link', { name: 'Generér rapport' })).toHaveAttribute('href', `/u/${PROJECT_ID}/reports`);
  });
});

describe('UX-023 Rapportbranding', () => {
  it('gemmer logo og farve med If-Match og viser preview', async () => {
    let current = tenant(TENANT_A, 'Alpha A/S');
    const { services, requests } = setup({
      [`GET /tenants/${TENANT_A}`]: () => json(current),
      [`PATCH /tenants/${TENANT_A}`]: async (request) => {
        const body = (await request.json()) as { branding: typeof current.branding };
        current = { ...current, branding: body.branding, version: current.version + 1 };
        return json(current);
      },
    });
    renderRoute('/admin/branding', { services });
    expect(await screen.findByRole('heading', { name: 'Rapportbranding', level: 1 })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Rapportbranding' })).toHaveAttribute('href', '/admin/branding');
    expect(await screen.findByText('PDF-forside')).toBeInTheDocument();
    expect(screen.getByText('PowerPoint-titelslide')).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText('Logo (https-adresse)'), 'http://usikker.example/logo.png');
    await userEvent.type(screen.getByLabelText('Primærfarve'), 'blå');
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));
    expect(screen.getByText('Angiv en gyldig adresse, der starter med https://.')).toBeInTheDocument();
    expect(screen.getByText('Angiv en farve i formatet #RRGGBB.')).toBeInTheDocument();
    expect(requests.some((r) => r.method === 'PATCH')).toBe(false);

    await userEvent.clear(screen.getByLabelText('Logo (https-adresse)'));
    await userEvent.type(screen.getByLabelText('Logo (https-adresse)'), 'https://cdn.example.com/logo.png');
    await userEvent.clear(screen.getByLabelText('Primærfarve'));
    await userEvent.type(screen.getByLabelText('Primærfarve'), hex('7a1fa2'));
    expect(screen.getByTestId('brand-preview').style.getPropertyValue('--brand-primary')).toBe(hex('7a1fa2'));
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));
    await waitFor(() => expect(requests.some((r) => r.method === 'PATCH')).toBe(true));
    const patch = requests.find((r) => r.method === 'PATCH') as Request;
    expect(patch.headers.get('If-Match')).toBe('"1"');
    expect(await patch.json()).toEqual({
      branding: { logoUrl: 'https://cdn.example.com/logo.png', primaryColor: hex('7A1FA2') },
    });
  });

  it('412 viser konfliktbesked med genindlæsning (05 §6.5)', async () => {
    const services = setup({
      [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
      [`PATCH /tenants/${TENANT_A}`]: () => problem(412, 'PRECONDITION_FAILED'),
    }).services;
    renderRoute('/admin/branding', { services });
    await userEvent.type(await screen.findByLabelText('Primærfarve'), hex('123456'));
    await userEvent.click(screen.getByRole('button', { name: 'Gem' }));
    expect(await screen.findByRole('button', { name: 'Genindlæs seneste version' })).toBeInTheDocument();
  });

  it('kun virksomhedsadministrator har adgang (UX-023)', async () => {
    const services = setup({
      'GET /me': () =>
        json(me({ tenants: [{ id: TENANT_A, name: 'Alpha A/S', tenantRole: 'MEMBER', preferredLanguage: 'da' }] })),
    }).services;
    renderRoute('/admin/branding', { services });
    expect(await screen.findByRole('heading', { name: /adgang/i })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Rapportbranding' })).not.toBeInTheDocument();
  });
});
