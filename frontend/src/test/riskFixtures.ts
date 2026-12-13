/** Fælles testdata for Fase 6 (risici og vurderinger). Data følger 04-schemaerne. */
import type { components } from '../api/generated/schema';
import { json, me, TENANT_A, tenant } from './fakes';

type Project = components['schemas']['Project'];
type RiskDetail = components['schemas']['RiskDetail'];
type MatrixVersion = components['schemas']['MatrixVersion'];
type RiskColor = components['schemas']['RiskColor'];
type Assessment = components['schemas']['Assessment'];
type Rating = components['schemas']['Rating'];
type MitigatingAction = components['schemas']['MitigatingAction'];

export const PROJECT_ID = '55555555-5555-4555-8555-555555555555';
export const OTHER_PROJECT_ID = '66666666-6666-4666-8666-666666666666';
export const RISK_ID = '77777777-7777-4777-8777-777777777777';
export const MATRIX_ID = '88888888-8888-4888-8888-888888888888';
export const ADA = '33333333-3333-4333-8333-333333333333';
export const OBJ_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
export const CAT_ID = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';

export const project: Project = {
  id: PROJECT_ID,
  unitType: 'PROJECT',
  code: 'ERP',
  name: 'Nyt ERP',
  description: null,
  program: null,
  isActive: true,
  createdAt: '2026-12-01T00:00:00Z',
  version: 1,
};

export const otherProject: Project = { ...project, id: OTHER_PROJECT_ID, code: 'CRM', name: 'Nyt CRM' };

const ZONES: RiskColor[] = ['GREEN', 'YELLOW', 'ORANGE', 'RED'];
/** Farve bevidst uafhængig af score, så tests fanger scoreafledte farver (UX-A14). */
export function colorOf(p: number, i: number): RiskColor {
  return ZONES[(p * 3 + i) % 4] as RiskColor;
}

export function matrix(): MatrixVersion {
  const cells = [];
  for (let p = 1; p <= 5; p += 1) {
    for (let i = 1; i <= 5; i += 1) cells.push({ probability: p, impact: i, score: p * i, color: colorOf(p, i) });
  }
  const levels = (names: string[]) => names.map((labelDa, index) => ({ value: index + 1, labelDa, labelEn: labelDa }));
  return {
    id: MATRIX_ID,
    versionNumber: 2,
    scope: 'TENANT',
    probabilityLevels: levels(['Sjælden', 'Usandsynlig', 'Mulig', 'Sandsynlig', 'Næsten sikker']),
    impactLevels: levels(['Ubetydelig', 'Mindre', 'Moderat', 'Betydelig', 'Katastrofal']),
    cells,
    effectiveFrom: '2026-12-01T10:00:00Z',
    createdAt: '2026-12-01T10:00:00Z',
    createdBy: { id: ADA, displayName: 'Ada Admin', email: null, isActive: true },
  };
}

export function rating(probability: number, impact: number, overrides: Partial<Rating> = {}): Rating {
  return {
    probability,
    impact,
    rationale: `Begrundelse ${probability}×${impact}`,
    score: probability * impact,
    savedColor: colorOf(probability, impact),
    currentColor: colorOf(probability, impact),
    ...overrides,
  };
}

const unitRef = { id: PROJECT_ID, unitType: 'PROJECT' as const, code: 'ERP', name: 'Nyt ERP' };

export function risk(overrides: Partial<RiskDetail> = {}): RiskDetail {
  return {
    id: RISK_ID,
    riskCode: 'ERP-0001',
    title: 'Leverandørkonkurs',
    status: 'DRAFT',
    ownerUnit: unitRef,
    objective: null,
    category: null,
    owner: null,
    residual: null,
    inherent: null,
    target: null,
    nextReviewDate: null,
    isReviewOverdue: false,
    isDraft: true,
    createdAt: '2026-12-10T10:00:00Z',
    updatedAt: '2026-12-10T10:00:00Z',
    version: 3,
    lastAssessedAt: null,
    riskEvent: 'Leverandøren går konkurs',
    cause: null,
    consequence: null,
    linkedUnits: [],
    closedAt: null,
    closureReason: null,
    isDeleted: false,
    deletedAt: null,
    deletedBy: null,
    ...overrides,
  };
}

/** Kladde, hvor alle aktiveringskrav er opfyldt (RSK-010). */
export function readyDraft(): RiskDetail {
  return risk({
    objective: { id: OBJ_ID, name: 'Leveringssikkerhed', description: null, scopeType: 'TENANT', scopeId: null, isActive: true, version: 1 },
    category: { id: CAT_ID, name: 'Strategi', description: null, scopeType: 'TENANT', scopeId: null, isActive: true, version: 1 },
    cause: 'Svag økonomi',
    consequence: 'Forsinkelse',
    inherent: rating(4, 4),
    residual: rating(3, 2),
  });
}

export function assessment(overrides: Partial<Assessment> = {}): Assessment {
  return {
    id: '99999999-9999-4999-8999-999999999999',
    riskId: RISK_ID,
    assessmentUnit: unitRef,
    versionNumber: 1,
    inherent: rating(4, 4),
    residual: rating(3, 2),
    target: null,
    targetActionIds: [],
    matrixVersionId: MATRIX_ID,
    savedAt: '2026-12-11T09:00:00Z',
    savedBy: { id: ADA, displayName: 'Ada Admin', email: null, isActive: true },
    ...overrides,
  };
}

/** Fase 7: mitigerende handling (04 `MitigatingAction`). */
export function action(overrides: Partial<MitigatingAction> = {}): MitigatingAction {
  return {
    id: 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
    riskId: RISK_ID,
    description: 'Find alternativ leverandør',
    responsibleUserId: ADA,
    responsibleUser: { id: ADA, displayName: 'Ada Admin', email: null, isActive: true },
    deadline: '2027-01-31',
    status: 'IN_PROGRESS',
    expectedEffect: 'Lavere sandsynlighed',
    scope: 'COMMON',
    localUnitType: null,
    localUnitId: null,
    relevantUnitIds: [],
    createdAt: '2026-12-11T10:00:00Z',
    updatedAt: '2026-12-11T10:00:00Z',
    version: 1,
    ...overrides,
  };
}

export const page = <T>(items: T[], meta: Partial<{ hasMore: boolean; nextCursor: string | null }> = {}) =>
  json({ items, meta: { limit: 25, hasMore: false, nextCursor: null, ...meta } });

export const baseHandlers = {
  'GET /me': () => json(me()),
  [`GET /tenants/${TENANT_A}`]: () => json(tenant(TENANT_A, 'Alpha A/S')),
  'GET /programs': () => page([]),
  'GET /projects': () => page([project, otherProject]),
  [`GET /tenants/${TENANT_A}/members`]: () => page([]),
  [`GET /units/PROJECT/${PROJECT_ID}/matrix`]: () => json(matrix()),
};
