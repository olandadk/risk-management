import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { FakeAuthService, json, makeServices, problem } from '../../test/fakes';
import { renderRoute } from '../../test/render';
import {
  ADA,
  baseHandlers,
  CAT_ID,
  colorOf,
  OBJ_ID,
  OTHER_PROJECT_ID,
  page,
  PROJECT_ID,
  rating,
  readyDraft,
  risk,
  RISK_ID,
} from '../../test/riskFixtures';
import { activationChecklist, diffForUpdate, EMPTY_FORM, formFromRisk, validateForm } from './helpers';

const REGISTER = `GET /units/PROJECT/${PROJECT_ID}/risks`;
const DETAIL = `GET /risks/${RISK_ID}`;

function setup(handlers: Record<string, (request: Request) => Response | Promise<Response>>) {
  return makeServices(new FakeAuthService(), { ...baseHandlers, ...handlers });
}

beforeEach(() => sessionStorage.clear());

describe('helpers', () => {
  it('diffForUpdate sender kun ændrede felter og tom værdi som null', () => {
    const before = formFromRisk(readyDraft());
    expect(diffForUpdate(before, { ...before })).toEqual({});
    expect(diffForUpdate(before, { ...before, title: ' Ny titel ', cause: '' })).toEqual({ title: 'Ny titel', cause: null });
  });

  it('aktiveringschecklisten følger RSK-010 og kræver ikke Target eller ansvarlig', () => {
    expect(activationChecklist(risk()).filter((c) => !c.done).map((c) => c.item)).toEqual([
      'objective',
      'cause',
      'consequence',
      'category',
      'inherent',
      'residual',
    ]);
    expect(activationChecklist(readyDraft()).every((c) => c.done)).toBe(true);
  });

  it('aktive risici kan ikke få obligatoriske felter tømt; kladder kræver kun titel og Risk Event', () => {
    expect(Object.keys(validateForm(EMPTY_FORM, false))).toEqual(['title', 'riskEvent']);
    expect(Object.keys(validateForm({ ...EMPTY_FORM, title: 'x', riskEvent: 'y' }, true))).toEqual([
      'cause',
      'consequence',
      'objectiveId',
      'categoryId',
    ]);
  });
});

describe('UX-005 risikoregister', () => {
  it('viser egne risici med Risk ID, status og Residual-farve fra API og sender søgning/filter/sortering', async () => {
    const open = risk({
      id: 'r2',
      riskCode: 'ERP-0002',
      title: 'Nøglemedarbejder stopper',
      status: 'OPEN',
      isDraft: false,
      // Gemt farve er rød, men aktuel matrix siger grøn – registret viser aktuel (MAT-021).
      residual: rating(1, 1, { savedColor: 'RED', currentColor: 'GREEN' }),
      isReviewOverdue: true,
      nextReviewDate: '2026-12-01',
    });
    const { services, requests } = setup({
      [REGISTER]: () => page([risk(), open], { hasMore: true, nextCursor: 'cur-2' }),
    });
    renderRoute(`/u/${PROJECT_ID}/risks`, { services });

    const table = await screen.findByRole('table');
    const rows = within(table).getAllByRole('row');
    expect(rows[1]).toHaveTextContent('ERP-0001');
    expect(rows[1]).toHaveTextContent('Kladde');
    expect(rows[2]).toHaveTextContent('Open');
    expect(rows[2]).toHaveTextContent('Revurdering overskredet');
    expect(within(rows[2] as HTMLElement).getByText('Grøn')).toBeInTheDocument();
    expect(within(rows[2] as HTMLElement).queryByText('Rød')).not.toBeInTheDocument();

    const first = new URL((requests.find((r) => r.url.includes('/risks?')) as Request).url);
    expect(first.searchParams.get('sort')).toBe('riskCode');
    expect(first.searchParams.get('direction')).toBe('asc');

    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Søg i Risk ID/), 'konkurs');
    await user.click(screen.getByRole('button', { name: 'Søg' }));
    await waitFor(() => expect(requests.some((r) => new URL(r.url).searchParams.get('search') === 'konkurs')).toBe(true));

    await user.selectOptions(screen.getByLabelText('Status'), 'OPEN');
    await waitFor(() => expect(requests.some((r) => new URL(r.url).searchParams.get('status') === 'OPEN')).toBe(true));

    await user.click(screen.getByRole('button', { name: 'Risk ID' }));
    await waitFor(() => expect(requests.some((r) => new URL(r.url).searchParams.get('direction') === 'desc')).toBe(true));

    await user.click(await screen.findByRole('button', { name: 'Næste side' }));
    await waitFor(() => expect(requests.some((r) => new URL(r.url).searchParams.get('cursor') === 'cur-2')).toBe(true));
  });

  it('har adskilt fane for tilknyttede risici og tom tilstand uden fiktive data', async () => {
    const { services } = setup({
      [REGISTER]: () => page([]),
      [`GET /units/PROJECT/${PROJECT_ID}/linked-risks`]: () => page([]),
    });
    renderRoute(`/u/${PROJECT_ID}/risks`, { services });
    expect(await screen.findByText('Ingen risici endnu')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('tab', { name: 'Tilknyttede risici' }));
    expect(screen.getByRole('tab', { name: 'Tilknyttede risici' })).toHaveAttribute('aria-selected', 'true');
    expect(await screen.findByText('Ingen tilknyttede risici')).toBeInTheDocument();
  });
});

describe('UX-007 opret kladde', () => {
  it('validerer, sender kun titel og Risk Event med Idempotency-Key og viser serverens Risk ID', async () => {
    let created = false;
    const { services, requests } = setup({
      [`POST /units/PROJECT/${PROJECT_ID}/risks`]: () => {
        created = true;
        return json(risk({ riskCode: 'ERP-0042' }), 201);
      },
      [DETAIL]: () => json(risk({ riskCode: 'ERP-0042' })),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/new`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Opret kladde' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Formularen indeholder fejl');
    expect(created).toBe(false);
    expect(screen.getByLabelText(/Ansvarlig enhed/)).toHaveValue('ERP – Nyt ERP');

    await user.type(screen.getByLabelText(/^Titel/), 'Leverandørkonkurs');
    await user.type(screen.getByLabelText(/Foreløbig Risk Event/), 'Leverandøren går konkurs');
    await user.click(screen.getByRole('button', { name: 'Opret kladde' }));

    expect(await screen.findByText(/Risk ID ERP-0042 er tildelt/)).toBeInTheDocument();
    expect(screen.getByText(/Kladde – udfyld de obligatoriske oplysninger/)).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST') as Request;
    expect(post.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(await post.json()).toEqual({ title: 'Leverandørkonkurs', riskEvent: 'Leverandøren går konkurs' });
  });
});

describe('UX-008 risikodetalje', () => {
  it('aktiveringsknappen er deaktiveret, til checklisten er opfyldt', async () => {
    const { services } = setup({ [DETAIL]: () => json(risk()) });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    expect(await screen.findByRole('button', { name: 'Aktivér risiko' })).toBeDisabled();
    expect(screen.getByText('Inherent Risk gemt')).toBeInTheDocument();
  });

  it('aktiverer med If-Match og Idempotency-Key og viser API-valideringsfejl ved 422', async () => {
    let calls = 0;
    const { services, requests } = setup({
      [DETAIL]: () => json(readyDraft()),
      [`POST /risks/${RISK_ID}/activate`]: () => {
        calls += 1;
        return json(
          {
            type: 'about:blank',
            title: 'Validation',
            status: 422,
            code: 'VALIDATION_ERROR',
            traceId: 't',
            errors: [{ path: 'body.cause', message: 'Cause is required' }],
          },
          422,
          'application/problem+json',
        );
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    const button = await screen.findByRole('button', { name: 'Aktivér risiko' });
    expect(button).toBeEnabled();
    await userEvent.setup().click(button);
    expect(await screen.findByText('Cause is required')).toBeInTheDocument();
    const post = requests.find((r) => r.method === 'POST') as Request;
    expect(post.headers.get('If-Match')).toBe('"3"');
    expect(post.headers.get('Idempotency-Key')).toBeTruthy();
    expect(calls).toBe(1);
  });

  it('gemmer kun ændrede kernefelter med If-Match og viser konflikt ved 412', async () => {
    const { services, requests } = setup({
      [DETAIL]: () => json(readyDraft()),
      [`GET /units/PROJECT/${PROJECT_ID}/risk-objectives`]: () => page([readyDraft().objective]),
      [`GET /units/PROJECT/${PROJECT_ID}/risk-categories`]: () => page([readyDraft().category]),
      [`GET /units/PROJECT/${PROJECT_ID}/members`]: () => page([]),
      [`PATCH /risks/${RISK_ID}`]: () => problem(412, 'PRECONDITION_FAILED'),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    const user = userEvent.setup();
    const cause = await screen.findByLabelText(/^Cause/);
    // Katalogvalg indlæses asynkront; den gemte værdi vælges, når valgmulighederne findes.
    await waitFor(() => expect(screen.getByLabelText(/^Risk Objective/)).toHaveValue(OBJ_ID));
    await waitFor(() => expect(screen.getByLabelText(/^Risikokategori/)).toHaveValue(CAT_ID));
    await user.clear(cause);
    await user.type(cause, 'Ny årsag');
    await user.click(screen.getByRole('button', { name: 'Gem ændringer' }));

    expect(await screen.findByText(/En anden har ændret data/)).toBeInTheDocument();
    expect(screen.getByText(/Cause: Ny årsag/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Genindlæs seneste version' })).toBeInTheDocument();
    const patch = requests.find((r) => r.method === 'PATCH') as Request;
    expect(patch.headers.get('If-Match')).toBe('"3"');
    expect(await patch.json()).toEqual({ cause: 'Ny årsag' });
  });

  it('lukker en aktiv risiko med obligatorisk begrundelse og lukkedato', async () => {
    const active = { ...readyDraft(), status: 'OPEN' as const, isDraft: false, version: 7 };
    const { services, requests } = setup({
      [DETAIL]: () => json(active),
      [`GET /units/PROJECT/${PROJECT_ID}/risk-objectives`]: () => page([]),
      [`GET /units/PROJECT/${PROJECT_ID}/risk-categories`]: () => page([]),
      [`GET /units/PROJECT/${PROJECT_ID}/members`]: () => page([]),
      [`POST /risks/${RISK_ID}/close`]: () => json({ ...active, status: 'CLOSED', version: 8 }),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Luk risiko' }));
    const dialog = await screen.findByRole('dialog', { name: 'Luk ERP-0001' });
    await user.click(within(dialog).getByRole('button', { name: 'Luk risiko' }));
    expect(within(dialog).getByText('Feltet skal udfyldes.')).toBeInTheDocument();
    expect(requests.some((r) => r.url.endsWith('/close'))).toBe(false);

    await user.type(within(dialog).getByLabelText(/Begrundelse for lukning/), 'Leverandør skiftet');
    await user.click(within(dialog).getByRole('button', { name: 'Luk risiko' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const post = requests.find((r) => r.url.endsWith('/close')) as Request;
    expect(post.headers.get('If-Match')).toBe('"7"');
    const body = (await post.json()) as { reason: string; closedOn: string };
    expect(body.reason).toBe('Leverandør skiftet');
    expect(body.closedOn).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it('viser risikoen skrivebeskyttet i en anden enheds kontekst (Tilknyttet fra)', async () => {
    // Kontekst: anden enhed (CRM) → risikoen ejes af ERP.
    const { services } = setup({ [DETAIL]: () => json(readyDraft()) });
    renderRoute(`/u/${OTHER_PROJECT_ID}/risks/${RISK_ID}`, { services });
    expect(await screen.findByText('Tilknyttet fra Nyt ERP')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Gem ændringer' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Aktivér risiko' })).not.toBeInTheDocument();
    expect(screen.getByText('Svag økonomi')).toBeInTheDocument();
  });

  it('ukendt sektion og utilgængelig risiko giver neutral 404', async () => {
    const { services } = setup({ [DETAIL]: () => problem(404, 'NOT_FOUND') });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    expect(await screen.findByText('Siden blev ikke fundet')).toBeInTheDocument();
  });

  it('deep-linker til sektionen Handlinger med neutral tom tilstand', async () => {
    const { services } = setup({ [DETAIL]: () => json(readyDraft()), [`GET /risks/${RISK_ID}/actions`]: () => page([]) });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/actions`, { services });
    expect(await screen.findByText('Ingen handlinger endnu')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Handlinger' })).toHaveAttribute('aria-current', 'page');
  });
});

describe('UX-016 papirkurv og flow 8.6', () => {
  it('flytter til papirkurv med begrundelse og If-Match fra registret', async () => {
    const { services, requests } = setup({
      [REGISTER]: () => page([risk({ version: 5 })]),
      [`DELETE /risks/${RISK_ID}`]: () => new Response(null, { status: 204 }),
    });
    renderRoute(`/u/${PROJECT_ID}/risks`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Flyt til papirkurv' }));
    const dialog = await screen.findByRole('dialog', { name: 'Flyt ERP-0001 til papirkurven' });
    expect(dialog).toHaveTextContent('ERP-0001 Leverandørkonkurs');
    await user.type(within(dialog).getByLabelText(/Begrundelse/), 'Dublet');
    await user.click(within(dialog).getByRole('button', { name: 'Flyt til papirkurv' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    const del = requests.find((r) => r.method === 'DELETE') as Request;
    expect(del.headers.get('If-Match')).toBe('"5"');
    expect(await del.json()).toEqual({ reason: 'Dublet' });
  });

  it('lister slettede risici med tidligere status og gendanner med link til risikoen', async () => {
    const deleted = risk({
      status: 'MITIGATING',
      isDraft: false,
      version: 9,
      isDeleted: true,
      deletedAt: '2026-12-12T14:30:00Z',
      deletedBy: { id: ADA, displayName: 'Ada Admin', email: null, isActive: true },
    });
    const { services, requests } = setup({
      [`GET /units/PROJECT/${PROJECT_ID}/trash`]: () => page([deleted]),
      [`POST /risks/${RISK_ID}/restore`]: () => json({ ...deleted, isDeleted: false, version: 10 }),
    });
    renderRoute(`/u/${PROJECT_ID}/trash`, { services });
    const table = await screen.findByRole('table');
    expect(within(table).getByText('Mitigating')).toBeInTheDocument();
    // F6-11 (UX-016): slettet af og slettet tidspunkt.
    expect(within(table).getByRole('columnheader', { name: 'Slettet af' })).toBeInTheDocument();
    expect(within(table).getByRole('columnheader', { name: 'Slettet tidspunkt' })).toBeInTheDocument();
    const row = within(table).getAllByRole('row')[1] as HTMLElement;
    expect(row).toHaveTextContent('Ada Admin');
    expect(row).toHaveTextContent('2026');
    const user = userEvent.setup();
    await user.click(within(table).getByRole('button', { name: 'Gendan' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('gendannes med status Mitigating');
    await user.click(within(dialog).getByRole('button', { name: 'Gendan' }));
    expect(await screen.findByRole('link', { name: 'Åbn ERP-0001' })).toHaveAttribute(
      'href',
      `/u/${PROJECT_ID}/risks/${RISK_ID}`,
    );
    const post = requests.find((r) => r.url.endsWith('/restore')) as Request;
    expect(post.headers.get('If-Match')).toBe('"9"');
    expect(post.headers.get('Idempotency-Key')).toBeTruthy();
  });
});

// Sikrer, at testdata ikke ved et uheld bruger scoreafledte farver.
it('fixture-farver er uafhængige af score', () => {
  expect(colorOf(1, 1)).not.toBe(colorOf(1, 2));
});
