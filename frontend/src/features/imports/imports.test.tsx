/**
 * Fase 9 – UX-014 Excel-import (flow 8.7, UX-A28–UX-A31). Fake API følger 04-schemaerne
 * (ImportPreview, ImportConfirm, ImportResult); ingen polling (05 §13.4).
 */
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { FakeAuthService, json, makeServices, problem } from '../../test/fakes';
import { renderRoute } from '../../test/render';
import { baseHandlers, CAT_ID, page, PROJECT_ID } from '../../test/riskFixtures';
import { formatBytes, groupIssues, isXlsx, type ImportIssue, type ImportPreview, type ImportResult } from './api';

const BATCH_ID = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc';
const LOCAL_ID = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd';
const PREVIEW_PATH = `/units/PROJECT/${PROJECT_ID}/imports/preview`;
const BATCH_PATH = `/imports/batches/${BATCH_ID}`;

function issue(overrides: Partial<ImportIssue> = {}): ImportIssue {
  return { severity: 'WARNING', sheet: 'Risks', row: 3, column: 'Årsag (Cause)', code: 'WILL_BE_DRAFT', message: 'Draft', ...overrides };
}

function preview(overrides: Partial<ImportPreview> = {}): ImportPreview {
  return {
    batchId: BATCH_ID,
    fileName: 'risici.xlsx',
    contentHash: 'a'.repeat(64),
    riskCount: 2,
    actionCount: 3,
    draftCount: 1,
    isDuplicate: false,
    canConfirm: true,
    issues: [issue(), issue({ code: 'UNKNOWN_CATALOG_VALUE', column: 'Kategori', message: 'Unknown' })],
    unknownObjectives: [],
    unknownCategories: ['Ny kategori'],
    rows: [
      {
        rowNumber: 2,
        importReference: 'R1',
        title: 'Leverandørsvigt',
        willBeDraft: false,
        status: 'MITIGATING',
        objectiveName: 'Tid',
        categoryName: 'Ny kategori',
        inherentScore: 20,
        residualScore: 12,
        targetScore: 4,
      },
      { rowNumber: 3, importReference: 'R2', title: 'Kladde-risiko', willBeDraft: true, status: 'DRAFT' },
    ],
    expiresAt: '2026-12-14T12:00:00Z',
    ...overrides,
  };
}

const RESULT: ImportResult = { batchId: BATCH_ID, createdRiskCount: 2, createdActionCount: 3, draftCount: 1 };

const category = (id: string, name: string, isActive = true) => ({
  id,
  name,
  description: null,
  isActive,
  isLocal: false,
  unitId: null,
  version: 1,
  createdAt: '2026-12-01T00:00:00Z',
  updatedAt: '2026-12-01T00:00:00Z',
});

function setup(
  current: () => ImportPreview = () => preview(),
  extra: Record<string, (request: Request) => Response | Promise<Response>> = {},
) {
  return makeServices(new FakeAuthService(), {
    ...baseHandlers,
    [`POST ${PREVIEW_PATH}`]: () => json(current()),
    [`GET ${BATCH_PATH}`]: () => json(current()),
    [`GET /units/PROJECT/${PROJECT_ID}/risk-objectives`]: () => page([]),
    [`GET /units/PROJECT/${PROJECT_ID}/risk-categories`]: () => page([category(CAT_ID, 'Leverandør')]),
    [`GET /units/PROJECT/${PROJECT_ID}/risks`]: () => page([]),
    [`POST ${BATCH_PATH}/confirm`]: () => json(RESULT),
    ...extra,
  });
}

const xlsx = (name = 'risici.xlsx') => new File(['PK'], name, { type: '' });

beforeEach(() => sessionStorage.clear());

describe('importhjælpere', () => {
  it('accepterer kun .xlsx i browseren (UX-014 trin 1)', () => {
    expect(isXlsx(xlsx('Risici.XLSX'))).toBe(true);
    expect(isXlsx(xlsx('risici.xlsm'))).toBe(false);
    expect(isXlsx(xlsx('risici.csv'))).toBe(false);
  });

  it('formaterer filstørrelse', () => {
    expect(formatBytes(512, 'da')).toBe('512 B');
    expect(formatBytes(1536, 'da')).toBe('1,5 KB');
    expect(formatBytes(5 * 1024 * 1024, 'en')).toBe('5 MB');
  });

  it('adskiller blokerende fejl, advarsler og katalogværdier (UX-014 trin 2)', () => {
    const groups = groupIssues([
      issue({ severity: 'ERROR', code: 'REQUIRED' }),
      issue(),
      issue({ code: 'AMBIGUOUS_CATALOG_VALUE' }),
      issue({ code: 'UNKNOWN_CATALOG_VALUE' }),
    ]);
    expect(groups.errors.map((i) => i.code)).toEqual(['REQUIRED']);
    expect(groups.warnings.map((i) => i.code)).toEqual(['WILL_BE_DRAFT']);
  });
});

describe('UX-014 Excel-import', () => {
  it('trin 1: viser navigation, skabelon, filnavn og størrelse og afviser andre filtyper', async () => {
    const { services, requests } = setup();
    renderRoute(`/u/${PROJECT_ID}/imports/new`, { services });
    expect(await screen.findByRole('heading', { name: 'Importér Excel' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Import' })).toHaveAttribute('href', `/u/${PROJECT_ID}/imports/new`);
    const stepper = screen.getByRole('list', { name: 'Importtrin' });
    expect(within(stepper).getByText('Skabelon og fil').closest('li')).toHaveAttribute('aria-current', 'step');
    expect(screen.getByText(/arkene »Risks« og »Mitigating Actions«/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Validér fil' })).toBeDisabled();

    const dropzone = screen.getByText('Træk en .xlsx-fil hertil, eller klik for at vælge').closest('label') as HTMLElement;
    fireEvent.drop(dropzone, { dataTransfer: { files: [xlsx('risici.csv')] } });
    expect(await screen.findByText('Vælg en Excel-fil i formatet .xlsx.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Validér fil' })).toBeDisabled();

    const huge = new File(['PK'], 'stor.xlsx');
    Object.defineProperty(huge, 'size', { value: 5 * 1024 * 1024 + 1 });
    await userEvent.upload(screen.getByLabelText(/Træk en .xlsx-fil hertil/), huge);
    expect(await screen.findByText('Filen er større end 5 MB.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Validér fil' })).toBeDisabled();

    await userEvent.upload(screen.getByLabelText(/Træk en .xlsx-fil hertil/), new File(['x'.repeat(2048)], 'risici.xlsx'));
    expect(screen.getByTestId('import-file')).toHaveTextContent('risici.xlsx · 2 KB');
    expect(screen.queryByText('Vælg en Excel-fil i formatet .xlsx.')).not.toBeInTheDocument();
    expect(requests.some((r) => r.url.includes('/imports/preview'))).toBe(false);
  });

  it('henter skabelonen på det valgte sprog', async () => {
    const { services, requests } = setup(undefined, {
      'GET /imports/template': () =>
        new Response(new Blob(['PK']), {
          headers: { 'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' },
        }),
    });
    renderRoute(`/u/${PROJECT_ID}/imports/new`, { services });
    await userEvent.selectOptions(await screen.findByLabelText('Sprog for skabelon'), 'en');
    await userEvent.click(screen.getByRole('button', { name: 'Download Excel-skabelon' }));
    await waitFor(() => expect(requests.some((r) => r.url.includes('/imports/template?language=en'))).toBe(true));
    const request = requests.find((r) => r.url.includes('/imports/template')) as Request;
    expect(request.headers.get('X-Tenant-ID')).toBeTruthy();
  });

  it('gennemfører hele guiden med lokal katalogværdi og viser resultatet (UX-A28, UX-A29)', async () => {
    const { services, requests } = setup();
    const { router } = renderRoute(`/u/${PROJECT_ID}/imports/new`, { services });
    await userEvent.upload(await screen.findByLabelText(/Træk en .xlsx-fil hertil/), xlsx());
    await userEvent.click(screen.getByRole('button', { name: 'Validér fil' }));

    // Trin 2 – validering og katalogmatching
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${PROJECT_ID}/imports/${BATCH_ID}`));
    const upload = requests.find((r) => r.method === 'POST' && r.url.includes('/imports/preview')) as Request;
    expect(upload.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(upload.headers.get('Content-Type')).toMatch(/^multipart\/form-data; boundary=/);
    // jsdom/undici navngiver jsdom-File som »blob«; browseren sender filnavnet (3. argument til append).
    const body = await upload.text();
    expect(body).toMatch(/Content-Disposition: form-data; name="file"; filename=/);
    expect(body).toContain('PK');

    expect(await screen.findByRole('heading', { name: 'Blokerende fejl (0)' })).toBeInTheDocument();
    const warnings = screen.getByRole('heading', { name: 'Advarsler (1)' }).closest('section') as HTMLElement;
    expect(within(warnings).getByText('Aktiveringsoplysninger mangler – risikoen oprettes som kladde.')).toBeInTheDocument();
    expect(within(warnings).getByText('Årsag (Cause)')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Ukendte katalogværdier' })).toBeInTheDocument();
    const next = screen.getByRole('button', { name: 'Næste' });
    expect(next).toBeDisabled();
    await userEvent.selectOptions(await screen.findByLabelText(/Ny kategori/), 'local');
    await userEvent.click(next);

    // Trin 3 – forhåndsvisning
    const summary = screen.getByRole('heading', { name: 'Opsummering' }).closest('section') as HTMLElement;
    const value = (label: string) => within(summary).getByText(label).nextElementSibling?.textContent;
    expect([value('Risici'), value('Handlinger'), value('Bliver kladder'), value('Aktiveres')]).toEqual(['2', '3', '1', '1']);
    expect(within(summary).getByText('Kategori: Ny kategori')).toBeInTheDocument();
    const [, first, second] = within(
      screen.getByRole('heading', { name: 'Risici i filen' }).closest('section') as HTMLElement,
    ).getAllByRole('row') as [HTMLElement, HTMLElement, HTMLElement];
    expect(within(first).getAllByRole('cell').map((c) => c.textContent)).toEqual([
      'R1',
      'Leverandørsvigt',
      'Mitigating',
      'Tid',
      'Ny kategori',
      '20',
      '12',
      '4',
    ]);
    expect(within(second).getByText('Kladde')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));

    // Trin 4 – eksplicit bekræftelse
    await userEvent.click(screen.getByRole('button', { name: 'Importér' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Importér' }));
    expect(await screen.findByRole('heading', { name: 'Importen er gennemført' })).toBeInTheDocument();
    const confirm = requests.find((r) => r.url.endsWith('/confirm')) as Request;
    expect(confirm.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(await confirm.json()).toEqual({
      acceptDuplicate: false,
      objectiveResolutions: [],
      categoryResolutions: [{ sourceValue: 'Ny kategori', resolution: 'CREATE_LOCAL' }],
    });
    expect(screen.getByText(BATCH_ID)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Gå til risikoregisteret' })).toHaveAttribute('href', `/u/${PROJECT_ID}/risks`);
    expect(within(screen.getByRole('list', { name: 'Importtrin' })).getByText('Bekræftelse').closest('li')).toHaveAttribute(
      'aria-current',
      'step',
    );
  });

  it('blokerende fejl forhindrer fortsættelse og vises med ark, række og kolonne (IMP-003)', async () => {
    const blocked = preview({
      canConfirm: false,
      unknownCategories: [],
      issues: [issue({ severity: 'ERROR', code: 'STATUS_NOT_IMPORTABLE', row: 2, column: 'Status', message: 'Closed' })],
    });
    renderRoute(`/u/${PROJECT_ID}/imports/${BATCH_ID}`, { services: setup(() => blocked).services });
    const errors = (await screen.findByRole('heading', { name: 'Blokerende fejl (1)' })).closest('section') as HTMLElement;
    expect(within(errors).getAllByRole('cell').map((c) => c.textContent)).toEqual([
      'Risks',
      '2',
      'Status',
      'Lukkede risici kan ikke importeres.',
    ]);
    expect(screen.getByRole('button', { name: 'Næste' })).toBeDisabled();
    expect(screen.getByRole('link', { name: 'Upload en rettet fil' })).toHaveAttribute('href', `/u/${PROJECT_ID}/imports/new`);
  });

  it('flertydig værdi kan kun matches til en eksisterende post (IMP-017)', async () => {
    const services = setup(() => preview({ unknownCategories: ['dublet'] }), {
      [`GET /units/PROJECT/${PROJECT_ID}/risk-categories`]: () =>
        page([category(CAT_ID, 'Dublet'), category(LOCAL_ID, ' DUBLET ')]),
    }).services;
    renderRoute(`/u/${PROJECT_ID}/imports/${BATCH_ID}`, { services });
    const select = await screen.findByLabelText(/dublet/);
    await waitFor(() => expect(within(select).getAllByRole('option')).toHaveLength(3));
    expect(within(select).queryByRole('option', { name: 'Opret lokalt for enheden' })).not.toBeInTheDocument();
    expect(screen.getByText('Matcher flere værdier – vælg den rigtige.')).toBeInTheDocument();
  });

  it('dubletfil kræver eksplicit valg og sender acceptDuplicate (UX-A30)', async () => {
    const { services, requests } = setup(() => preview({ isDuplicate: true, unknownCategories: [], issues: [] }));
    renderRoute(`/u/${PROJECT_ID}/imports/${BATCH_ID}`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Næste' }));
    expect(screen.getByText(/Eksisterende risici bliver aldrig opdateret eller flettet/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Annullér' })).toHaveAttribute('href', `/u/${PROJECT_ID}/risks`);
    const next = screen.getByRole('button', { name: 'Næste' });
    expect(next).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Fortsæt og opret alle som nye' }));
    await userEvent.click(next);
    await userEvent.click(screen.getByRole('button', { name: 'Importér' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Importér' }));
    await screen.findByRole('heading', { name: 'Importen er gennemført' });
    const confirm = requests.find((r) => r.url.endsWith('/confirm')) as Request;
    expect((await confirm.json()).acceptDuplicate).toBe(true);
  });

  it('mislykket import viser, at intet er oprettet, og retry genbruger nøglen (UX-A31, 05 §13.4)', async () => {
    let calls = 0;
    const { services, requests } = setup(() => preview({ unknownCategories: [], issues: [] }), {
      [`POST ${BATCH_PATH}/confirm`]: () => (++calls === 1 ? problem(500, 'INTERNAL_ERROR') : json(RESULT)),
    });
    renderRoute(`/u/${PROJECT_ID}/imports/${BATCH_ID}`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Næste' }));
    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));
    await userEvent.click(screen.getByRole('button', { name: 'Importér' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Importér' }));
    expect(await screen.findByText('Importen blev ikke gennemført. Ingen data er oprettet.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Prøv igen' }));
    await screen.findByRole('heading', { name: 'Importen er gennemført' });
    const keys = requests.filter((r) => r.url.endsWith('/confirm')).map((r) => r.headers.get('Idempotency-Key'));
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBe(keys[1]);
  });

  it('udløbet preview giver konflikttekst og mulighed for at starte forfra (F9-07)', async () => {
    const services = setup(() => preview({ unknownCategories: [], issues: [] }), {
      [`POST ${BATCH_PATH}/confirm`]: () => problem(409, 'CONFLICT'),
    }).services;
    renderRoute(`/u/${PROJECT_ID}/imports/${BATCH_ID}`, { services });
    await userEvent.click(await screen.findByRole('button', { name: 'Næste' }));
    await userEvent.click(screen.getByRole('button', { name: 'Næste' }));
    await userEvent.click(screen.getByRole('button', { name: 'Importér' }));
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Importér' }));
    const alert = (await screen.findByText(/Forhåndsvisningen kan ikke længere bekræftes/)).closest('[role="alert"]') as HTMLElement;
    expect(within(alert).getByRole('link', { name: 'Start forfra' })).toHaveAttribute('href', `/u/${PROJECT_ID}/imports/new`);
  });

  it('for stor fil vises som 413-fejl uden at forlade trin 1', async () => {
    const services = setup(undefined, { [`POST ${PREVIEW_PATH}`]: () => problem(413, 'PAYLOAD_TOO_LARGE') }).services;
    const { router } = renderRoute(`/u/${PROJECT_ID}/imports/new`, { services });
    await userEvent.upload(await screen.findByLabelText(/Træk en .xlsx-fil hertil/), xlsx());
    await userEvent.click(screen.getByRole('button', { name: 'Validér fil' }));
    expect(await screen.findByText('Filen er for stor.')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/u/${PROJECT_ID}/imports/new`);
  });

  it('registeret har sekundær handling »Importér Excel« (05 §7.5)', async () => {
    renderRoute(`/u/${PROJECT_ID}/risks`, { services: setup().services });
    expect(await screen.findByRole('link', { name: 'Importér Excel' })).toHaveAttribute('href', `/u/${PROJECT_ID}/imports/new`);
  });
});
