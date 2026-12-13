/**
 * Fase 7 (UX-006, UX-008–UX-013): tilknytninger, ejerskifte, handlinger, opfølgning og
 * dokumentlinks. Fake API følger 04-schemaerne.
 */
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
  CAT_ID,
  OBJ_ID,
  matrix,
  OTHER_PROJECT_ID,
  page,
  PROJECT_ID,
  rating,
  readyDraft,
  RISK_ID,
} from '../../test/riskFixtures';
import { isHttpsUrl } from '../followup/api';
import { isActionOverdue, targetCandidates } from './api';

type FollowUpEntry = components['schemas']['FollowUpEntry'];
type DocumentLink = components['schemas']['DocumentLink'];

const DETAIL = `GET /risks/${RISK_ID}`;
const ACTIONS = `/risks/${RISK_ID}/actions`;
const ADA_USER = { id: ADA, displayName: 'Ada Admin', email: null, isActive: true };
const otherRef = { id: OTHER_PROJECT_ID, unitType: 'PROJECT' as const, code: 'CRM', name: 'Nyt CRM' };
const LINK_ID = 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee';

/** Aktiv risiko ejet af ERP og tilknyttet CRM. */
function linkedRisk() {
  return {
    ...readyDraft(),
    status: 'OPEN' as const,
    isDraft: false,
    linkedUnits: [{ id: LINK_ID, unit: otherRef, createdAt: '2026-12-12T10:00:00Z' }],
  };
}

function setup(handlers: Record<string, (request: Request) => Response | Promise<Response>>) {
  return makeServices(new FakeAuthService(), {
    ...baseHandlers,
    [`GET /units/PROJECT/${OTHER_PROJECT_ID}/matrix`]: () => problem(404, 'NOT_FOUND'),
    [`GET /units/PROJECT/${PROJECT_ID}/members`]: () =>
      page([{ id: 'm1', user: ADA_USER, role: 'UNIT_ADMIN', isActive: true, version: 1 }]),
    [`GET /units/PROJECT/${OTHER_PROJECT_ID}/members`]: () =>
      page([{ id: 'm2', user: ADA_USER, role: 'UNIT_ADMIN', isActive: true, version: 1 }]),
    [`GET /risks/${RISK_ID}/assessment-drafts`]: () => problem(404, 'NOT_FOUND'),
    ...handlers,
  });
}

beforeEach(() => sessionStorage.clear());

describe('helpers', () => {
  it('markerer kun åbne handlinger som overskredne (UX-010)', () => {
    const today = '2027-02-01';
    expect(isActionOverdue({ status: 'NOT_STARTED', deadline: '2027-01-31' }, today)).toBe(true);
    expect(isActionOverdue({ status: 'IN_PROGRESS', deadline: '2027-01-31' }, today)).toBe(true);
    expect(isActionOverdue({ status: 'COMPLETED', deadline: '2027-01-31' }, today)).toBe(false);
    expect(isActionOverdue({ status: 'CANCELLED', deadline: '2027-01-31' }, today)).toBe(false);
    expect(isActionOverdue({ status: 'IN_PROGRESS', deadline: '2027-02-01' }, today)).toBe(false);
  });

  it('tilbyder fælles og egne lokale handlinger, ikke aflyste (F7-12)', () => {
    const items = [
      action({ id: 'a' }),
      action({ id: 'b', status: 'CANCELLED' }),
      action({ id: 'c', scope: 'LOCAL', localUnitType: 'PROJECT', localUnitId: PROJECT_ID }),
      action({ id: 'd', scope: 'LOCAL', localUnitType: 'PROJECT', localUnitId: OTHER_PROJECT_ID }),
    ];
    expect(targetCandidates(items, PROJECT_ID).map((a) => a.id)).toEqual(['a', 'c']);
  });

  it('accepterer kun https-links uden brugeroplysninger (DOC-002)', () => {
    expect(isHttpsUrl('https://firma.sharepoint.com/sites/risk/doc.docx')).toBe(true);
    expect(isHttpsUrl('http://firma.sharepoint.com/doc')).toBe(false);
    expect(isHttpsUrl('javascript:alert(1)')).toBe(false);
    expect(isHttpsUrl('https://user:pw@firma.dk/doc')).toBe(false);
    expect(isHttpsUrl('ikke en url')).toBe(false);
  });
});

describe('UX-010 handlinger', () => {
  it('viser handlinger som kort med overskredet-markering kun for åbne handlinger', async () => {
    const { services } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET ${ACTIONS}`]: () =>
        page([
          action({ id: 'late', description: 'Forsinket plan', deadline: '2020-01-01', status: 'IN_PROGRESS' }),
          action({ id: 'done', description: 'Afsluttet plan', deadline: '2020-01-01', status: 'COMPLETED' }),
        ]),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/actions`, { services });
    const late = (await screen.findByRole('heading', { name: 'Forsinket plan' })).closest('li') as HTMLElement;
    const done = screen.getByRole('heading', { name: 'Afsluttet plan' }).closest('li') as HTMLElement;
    expect(within(late).getByText('Overskredet')).toBeInTheDocument();
    expect(within(done).queryByText('Overskredet')).not.toBeInTheDocument();
    expect(within(done).getByText('Completed')).toBeInTheDocument();
  });

  it('opretter fælles handling med Idempotency-Key og viser info ved Completed (ACT-006)', async () => {
    let body: unknown = null;
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET ${ACTIONS}`]: () => page([]),
      [`POST ${ACTIONS}`]: async (request) => {
        body = await request.json();
        return json(action(), 201);
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/actions`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Ny handling' }));
    const dialog = await screen.findByRole('dialog', { name: 'Ny mitigerende handling' });
    await user.click(within(dialog).getByRole('button', { name: 'Gem' }));
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Formularen indeholder fejl');
    expect(body).toBeNull();

    await user.type(within(dialog).getByLabelText(/^Beskrivelse/), 'Find alternativ leverandør');
    await waitFor(() => expect(within(dialog).getByRole('option', { name: 'Ada Admin' })).toBeInTheDocument());
    await user.selectOptions(within(dialog).getByLabelText(/^Ansvarlig/), ADA);
    await user.type(within(dialog).getByLabelText(/^Deadline/), '2027-01-31');
    await user.type(within(dialog).getByLabelText(/^Forventet effekt/), 'Lavere sandsynlighed');
    await user.selectOptions(within(dialog).getByLabelText(/^Status/), 'COMPLETED');
    expect(within(dialog).getByRole('note')).toHaveTextContent('Risikovurderingen ændres ikke automatisk');
    await user.click(within(dialog).getByRole('checkbox', { name: /CRM/ }));
    await user.click(within(dialog).getByRole('button', { name: 'Gem' }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toEqual({
      description: 'Find alternativ leverandør',
      responsibleUserId: ADA,
      deadline: '2027-01-31',
      status: 'COMPLETED',
      expectedEffect: 'Lavere sandsynlighed',
      scope: 'COMMON',
      relevantUnitIds: [OTHER_PROJECT_ID],
    });
    const post = requests.find((r) => r.method === 'POST') as Request;
    expect(post.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('redigerer kun ændrede felter med If-Match', async () => {
    let body: unknown = null;
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET ${ACTIONS}`]: () => page([action({ version: 4 })]),
      [`PATCH /actions/cccccccc-cccc-4ccc-8ccc-cccccccccccc`]: async (request) => {
        body = await request.json();
        return json(action({ status: 'COMPLETED', version: 5 }));
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/actions`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /Redigér: Find alternativ leverandør/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Redigér handling' });
    await user.selectOptions(within(dialog).getByLabelText(/^Status/), 'COMPLETED');
    await user.click(within(dialog).getByRole('button', { name: 'Gem' }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toEqual({ status: 'COMPLETED' });
    const patch = requests.find((r) => r.method === 'PATCH') as Request;
    expect(patch.headers.get('If-Match')).toBe('"4"');
  });

  it('i tilknyttet kontekst kan kun lokale handlinger oprettes og redigeres (ACT-003/ACT-004)', async () => {
    let body: unknown = null;
    const { services } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET ${ACTIONS}`]: () =>
        page([
          action({ id: 'common', description: 'Fælles plan' }),
          action({
            id: 'local',
            description: 'Lokal plan',
            scope: 'LOCAL',
            localUnitType: 'PROJECT',
            localUnitId: OTHER_PROJECT_ID,
          }),
        ]),
      [`POST ${ACTIONS}`]: async (request) => {
        body = await request.json();
        return json(action(), 201);
      },
    });
    renderRoute(`/u/${OTHER_PROJECT_ID}/risks/${RISK_ID}/actions`, { services });
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { name: 'Fælles plan' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Redigér: Fælles plan/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Redigér: Lokal plan/ })).toBeInTheDocument();
    expect(screen.getByText('Lokal for Nyt CRM')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Ny handling' }));
    const dialog = await screen.findByRole('dialog', { name: 'Ny mitigerende handling' });
    expect(within(dialog).getByLabelText(/^Scope/)).toBeDisabled();
    expect(within(dialog).queryByRole('option', { name: 'Fælles' })).not.toBeInTheDocument();
    await user.type(within(dialog).getByLabelText(/^Beskrivelse/), 'Lokal test');
    await waitFor(() => expect(within(dialog).getByRole('option', { name: 'Ada Admin' })).toBeInTheDocument());
    await user.selectOptions(within(dialog).getByLabelText(/^Ansvarlig/), ADA);
    await user.type(within(dialog).getByLabelText(/^Deadline/), '2027-03-01');
    await user.type(within(dialog).getByLabelText(/^Forventet effekt/), 'Lokal effekt');
    await user.click(within(dialog).getByRole('button', { name: 'Gem' }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({ scope: 'LOCAL', localUnitType: 'PROJECT', localUnitId: OTHER_PROJECT_ID });
    expect(body).not.toHaveProperty('relevantUnitIds');
  });
});

function entry(overrides: Partial<FollowUpEntry> = {}): FollowUpEntry {
  return {
    id: 'f1',
    riskId: RISK_ID,
    entryType: 'OBSERVATION',
    text: 'Leverandøren har varslet forsinkelse',
    createdAt: '2026-12-12T09:00:00Z',
    createdBy: ADA_USER,
    ...overrides,
  };
}

describe('UX-011 opfølgningslog', () => {
  it('viser logposter i serverens omvendte rækkefølge og tilføjer en post (FOL-010)', async () => {
    let body: unknown = null;
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET /risks/${RISK_ID}/follow-up-entries`]: () =>
        page([entry({ id: 'f2', entryType: 'DECISION', text: 'Nyeste beslutning' }), entry()]),
      [`POST /risks/${RISK_ID}/follow-up-entries`]: async (request) => {
        body = await request.json();
        return json(entry({ id: 'f3' }), 201);
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/followup`, { services });
    const user = userEvent.setup();
    const log = await screen.findByRole('list', { name: 'Opfølgningslog' });
    const items = within(log).getAllByRole('listitem');
    expect(items[0]).toHaveTextContent('Beslutning');
    expect(items[0]).toHaveTextContent('Nyeste beslutning');
    expect(items[1]).toHaveTextContent('Observation');

    await user.click(screen.getByRole('button', { name: 'Tilføj logpost' }));
    expect(screen.getByText('Feltet skal udfyldes.')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/^Type/), 'STATUS_UPDATE');
    await user.type(screen.getByLabelText(/^Tekst/), 'Plan godkendt');
    await user.click(screen.getByRole('button', { name: 'Tilføj logpost' }));
    await waitFor(() => expect(body).toEqual({ entryType: 'STATUS_UPDATE', text: 'Plan godkendt' }));
    const post = requests.find((r) => r.method === 'POST') as Request;
    expect(post.headers.get('Idempotency-Key')).toBeTruthy();
  });

  it('er read-only i tilknyttet kontekst og vises også i Historik (F7-06, F7-15)', async () => {
    const { services } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET /risks/${RISK_ID}/follow-up-entries`]: () => page([entry()]),
      [`GET /risks/${RISK_ID}/assessments`]: () => page([]),
    });
    renderRoute(`/u/${OTHER_PROJECT_ID}/risks/${RISK_ID}/followup`, { services });
    expect(await screen.findByText('Kun den ansvarlige enhed kan tilføje logposter.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Tilføj logpost' })).not.toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole('link', { name: 'Historik' }));
    const history = await screen.findByRole('region', { name: 'Opfølgningslog' });
    expect(await within(history).findByText('Leverandøren har varslet forsinkelse')).toBeInTheDocument();
  });
});

function docLink(overrides: Partial<DocumentLink> = {}): DocumentLink {
  return {
    id: 'd1',
    riskId: RISK_ID,
    title: 'Leverandøranalyse',
    url: 'https://firma.sharepoint.com/sites/risk/analyse.docx',
    documentType: 'Analyse',
    createdAt: '2026-12-12T09:00:00Z',
    createdBy: ADA_USER,
    ...overrides,
  };
}

describe('UX-012 dokumentlinks', () => {
  it('åbner links sikkert i ny fane og viser domænet', async () => {
    const { services } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET /risks/${RISK_ID}/document-links`]: () => page([docLink()]),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/documents`, { services });
    const link = await screen.findByRole('link', { name: /Leverandøranalyse/ });
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByText('firma.sharepoint.com')).toBeInTheDocument();
    expect(screen.getByText(/Adgangen styres af det eksterne system/)).toBeInTheDocument();
  });

  it('afviser ikke-https klientside og fjerner link uden If-Match', async () => {
    let created: unknown = null;
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET /risks/${RISK_ID}/document-links`]: () => page([docLink()]),
      [`POST /risks/${RISK_ID}/document-links`]: async (request) => {
        created = await request.json();
        return json(docLink({ id: 'd2' }), 201);
      },
      [`DELETE /risks/${RISK_ID}/document-links/d1`]: () => new Response(null, { status: 204 }),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}/documents`, { services });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/^Titel/), 'Referat');
    await user.type(screen.getByLabelText(/^URL/), 'http://firma.dk/referat');
    await user.click(screen.getByRole('button', { name: 'Tilføj link' }));
    expect(screen.getByText('Angiv en gyldig https-URL.')).toBeInTheDocument();
    expect(created).toBeNull();
    await user.clear(screen.getByLabelText(/^URL/));
    await user.type(screen.getByLabelText(/^URL/), 'https://firma.dk/referat');
    await user.click(screen.getByRole('button', { name: 'Tilføj link' }));
    await waitFor(() => expect(created).toEqual({ title: 'Referat', url: 'https://firma.dk/referat' }));

    await user.click(screen.getByRole('button', { name: 'Fjern: Leverandøranalyse' }));
    const dialog = await screen.findByRole('dialog', { name: 'Fjern dokumentlink?' });
    await user.click(within(dialog).getByRole('button', { name: 'Fjern' }));
    await waitFor(() => expect(requests.some((r) => r.method === 'DELETE')).toBe(true));
    const del = requests.find((r) => r.method === 'DELETE') as Request;
    expect(del.headers.get('If-Match')).toBeNull();
  });
});

describe('UX-008 tilknyttede enheder og ejerskifte', () => {
  it('tilknytter og fjerner enheder fra ejerkonteksten (LNK-002, F7-13)', async () => {
    let linked: unknown = null;
    const { services, requests } = setup({
      [DETAIL]: () => json(readyDraft()),
      [`POST /risks/${RISK_ID}/links`]: async (request) => {
        linked = await request.json();
        return json({ id: LINK_ID, unit: otherRef, createdAt: '2026-12-13T10:00:00Z' }, 201);
      },
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    const user = userEvent.setup();
    const panel = await screen.findByRole('region', { name: 'Tilknyttede enheder' });
    expect(within(panel).getByText('Risikoen er ikke tilknyttet andre enheder.')).toBeInTheDocument();
    await waitFor(() => expect(within(panel).getByRole('option', { name: 'CRM · Nyt CRM' })).toBeInTheDocument());
    expect(within(panel).queryByRole('option', { name: 'ERP · Nyt ERP' })).not.toBeInTheDocument();
    await user.selectOptions(within(panel).getByLabelText('Enhed, der skal tilknyttes'), OTHER_PROJECT_ID);
    await user.click(within(panel).getByRole('button', { name: 'Tilknyt enhed' }));
    await waitFor(() => expect(linked).toEqual({ unitType: 'PROJECT', unitId: OTHER_PROJECT_ID }));
    expect((requests.find((r) => r.method === 'POST') as Request).headers.get('Idempotency-Key')).toBeTruthy();
  });

  it('fjerner tilknytning uden If-Match (F7-03)', async () => {
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`DELETE /risks/${RISK_ID}/links/${LINK_ID}`]: () => new Response(null, { status: 204 }),
    });
    renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Fjern tilknytning: Nyt CRM' }));
    const dialog = await screen.findByRole('dialog', { name: 'Fjern tilknytning?' });
    expect(dialog).toHaveTextContent('Nyt CRM mister adgangen');
    await user.click(within(dialog).getByRole('button', { name: 'Fjern tilknytning' }));
    await waitFor(() => expect(requests.some((r) => r.method === 'DELETE')).toBe(true));
    expect((requests.find((r) => r.method === 'DELETE') as Request).headers.get('If-Match')).toBeNull();
  });

  it('overfører ejerskab med If-Match og Idempotency-Key og navigerer til ny ejer (RSK-027)', async () => {
    let body: unknown = null;
    const tenantObjective = { id: OBJ_ID, name: 'Leveringssikkerhed', description: null, scopeType: 'TENANT', scopeId: null, isActive: true, version: 1 };
    const tenantCategory = { id: CAT_ID, name: 'Strategi', description: null, scopeType: 'TENANT', scopeId: null, isActive: true, version: 1 };
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET /units/PROJECT/${OTHER_PROJECT_ID}/risk-objectives`]: () => page([tenantObjective]),
      [`GET /units/PROJECT/${OTHER_PROJECT_ID}/risk-categories`]: () => page([tenantCategory]),
      [`POST /risks/${RISK_ID}/transfer`]: async (request) => {
        body = await request.json();
        return json({ ...linkedRisk(), ownerUnit: otherRef, linkedUnits: [], version: 4 });
      },
    });
    const { router } = renderRoute(`/u/${PROJECT_ID}/risks/${RISK_ID}`, { services });
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Overfør ejerskab' }));
    const dialog = await screen.findByRole('dialog', { name: 'Overfør ejerskab' });
    expect(dialog).toHaveTextContent('Risk ID, UUID og al historik bevares');
    expect(within(dialog).getByRole('note')).toHaveTextContent('selv har gemt en vurdering');
    await waitFor(() => expect(within(dialog).getByRole('option', { name: 'CRM · Nyt CRM' })).toBeInTheDocument());
    await user.selectOptions(within(dialog).getByLabelText(/^Ny ansvarlig enhed/), OTHER_PROJECT_ID);
    await waitFor(() => expect(within(dialog).getByLabelText(/^Risk Objective/)).toHaveValue(OBJ_ID));
    await user.type(within(dialog).getByLabelText(/^Begrundelse/), 'Omorganisering');
    await user.click(within(dialog).getByRole('button', { name: 'Overfør ejerskab' }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toEqual({
      newOwnerUnitType: 'PROJECT',
      newOwnerUnitId: OTHER_PROJECT_ID,
      objectiveId: OBJ_ID,
      categoryId: CAT_ID,
      reason: 'Omorganisering',
    });
    const post = requests.find((r) => r.method === 'POST') as Request;
    expect(post.headers.get('If-Match')).toBe('"3"');
    expect(post.headers.get('Idempotency-Key')).toBeTruthy();
    await waitFor(() => expect(router.state.location.pathname).toBe(`/u/${OTHER_PROJECT_ID}/risks/${RISK_ID}`));
  });

  it('skjuler fælles kontroller i tilknyttet kontekst (UX-006, F7-16)', async () => {
    const { services } = setup({ [DETAIL]: () => json(linkedRisk()) });
    renderRoute(`/u/${OTHER_PROJECT_ID}/risks/${RISK_ID}`, { services });
    expect(await screen.findByText(/Risikoen ejes af Nyt ERP/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Overfør ejerskab' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Gem ændringer' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Fjern tilknytning/ })).not.toBeInTheDocument();
  });
});

describe('UX-009 tilknyttet vurdering (LNK-010, F7-08)', () => {
  it('viser ejerens fælles vurdering read-only og »Ikke vurderet« lokalt; gemmer via tilknyttet endpoint', async () => {
    let body: unknown = null;
    let saved = false;
    const linkedPath = `/units/PROJECT/${OTHER_PROJECT_ID}/linked-risks/${RISK_ID}/assessment`;
    const { services, requests } = setup({
      [DETAIL]: () => json(linkedRisk()),
      [`GET /units/PROJECT/${OTHER_PROJECT_ID}/matrix`]: () => json(matrix()),
      [`GET ${ACTIONS}`]: () => page([]),
      [`GET ${linkedPath}`]: () =>
        json(
          saved
            ? { status: 'ASSESSED', unit: otherRef, assessment: assessment({ assessmentUnit: otherRef }) }
            : { status: 'NOT_ASSESSED', unit: otherRef, assessment: null },
        ),
      [`POST ${linkedPath}`]: async (request) => {
        body = await request.json();
        saved = true;
        return json(assessment({ assessmentUnit: otherRef }), 201);
      },
    });
    renderRoute(`/u/${OTHER_PROJECT_ID}/risks/${RISK_ID}/assessment`, { services });
    const user = userEvent.setup();
    const owner = await screen.findByRole('region', { name: 'Den ansvarlige enheds fælles vurdering' });
    expect(within(owner).getByRole('article', { name: 'Residual Risk' })).toHaveTextContent('6');
    expect(await screen.findByText(/Ikke vurderet. Nyt CRM har endnu ikke gemt/)).toBeInTheDocument();

    await user.click(await screen.findByRole('button', { name: 'Opret lokal vurdering' }));
    const inherent = screen.getByRole('region', { name: 'Inherent Risk' });
    // Ejerens værdier kopieres aldrig til den lokale vurdering (LNK-010).
    expect(within(inherent).getByLabelText(/Begrundelse/)).toHaveValue('');
    await pickIn(user, 'Inherent Risk', 'Sandsynlighed', '3 Mulig');
    await pickIn(user, 'Inherent Risk', 'Konsekvens', '3 Moderat');
    await user.type(within(inherent).getByLabelText(/Begrundelse/), 'Lokal eksponering');
    await pickIn(user, 'Residual Risk', 'Sandsynlighed', '2 Usandsynlig');
    await pickIn(user, 'Residual Risk', 'Konsekvens', '2 Mindre');
    await user.type(within(screen.getByRole('region', { name: 'Residual Risk' })).getByLabelText(/Begrundelse/), 'Lokale tiltag');
    await user.click(screen.getByRole('button', { name: 'Gem vurdering' }));
    await waitFor(() => expect(body).not.toBeNull());
    expect(body).toMatchObject({
      assessmentUnitType: 'PROJECT',
      assessmentUnitId: OTHER_PROJECT_ID,
      inherent: { probability: 3, impact: 3, rationale: 'Lokal eksponering' },
      residual: { probability: 2, impact: 2, rationale: 'Lokale tiltag' },
      target: null,
      targetActionIds: [],
    });
    expect(requests.some((r) => r.method === 'POST' && new URL(r.url).pathname.endsWith(`/risks/${RISK_ID}/assessments`))).toBe(false);
    expect(await screen.findByRole('button', { name: 'Opdatér lokal vurdering' })).toBeInTheDocument();
  });
});

describe('UX-006 tilknyttede risici i registret', () => {
  it('viser ejerenhed, fælles Residual og enhedens egen lokale vurdering', async () => {
    const summary = { ...linkedRisk(), residual: rating(3, 2) };
    const { services } = setup({
      [`GET /units/PROJECT/${OTHER_PROJECT_ID}/risks`]: () => page([]),
      [`GET /units/PROJECT/${OTHER_PROJECT_ID}/linked-risks`]: () => page([summary]),
      [`GET /units/PROJECT/${OTHER_PROJECT_ID}/linked-risks/${RISK_ID}/assessment`]: () =>
        json({ status: 'NOT_ASSESSED', unit: otherRef, assessment: null }),
    });
    renderRoute(`/u/${OTHER_PROJECT_ID}/risks?tab=linked`, { services });
    const row = (await screen.findByRole('link', { name: 'ERP-0001' })).closest('tr') as HTMLElement;
    expect(row).toHaveTextContent('Nyt ERP');
    expect(row).toHaveTextContent('6');
    expect(await within(row).findByText('Ikke vurderet')).toBeInTheDocument();
    expect(within(row).queryByRole('button', { name: 'Flyt til papirkurv' })).not.toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: /Næste lokale revurdering/ })).not.toBeInTheDocument();
  });
});

async function pickIn(user: ReturnType<typeof userEvent.setup>, kind: string, axis: string, label: string) {
  const section = screen.getByRole('region', { name: kind });
  const group = within(section).getByRole('group', { name: new RegExp(axis) });
  await user.click(within(group).getByLabelText(label));
}
