import { createContext, useContext } from 'react';
import type { components } from '../api/generated/schema';
import type { Language } from '../i18n';

export type MeContext = components['schemas']['MeContext'];
export type TenantSummary = components['schemas']['TenantSummary'];

/**
 * Query keys (05 §13.2). Alt tenantfølsomt ligger under `['tenant', tenantId, …]`, så hele
 * grenen kan fjernes ved tenantskift (UX-A02).
 */
export const queryKeys = {
  me: ['me'] as const,
  tenantRoot: ['tenant'] as const,
  tenantConfig: (tenantId: string) => ['tenant', tenantId, 'config'] as const,
  /** Programmer og projekter, kalderen har adgang til (F4-05). */
  units: (tenantId: string) => ['tenant', tenantId, 'units'] as const,
  tenantMembers: (tenantId: string) => ['tenant', tenantId, 'members'] as const,
  unitMembers: (tenantId: string, unitId: string) => ['tenant', tenantId, 'unit', unitId, 'members'] as const,
  /** Kataloger (F5-06): `scope` er 'tenant' eller enhedens ID. */
  catalogRoot: (tenantId: string) => ['tenant', tenantId, 'catalog'] as const,
  catalog: (tenantId: string, kind: string, scope: string) => ['tenant', tenantId, 'catalog', kind, scope] as const,
  /** Alle matrixopslag deler præfiks, så publicering invaliderer arvende enheder (MAT-012). */
  matrixRoot: (tenantId: string) => ['tenant', tenantId, 'matrix'] as const,
  tenantMatrix: (tenantId: string) => ['tenant', tenantId, 'matrix', 'tenant'] as const,
  unitMatrix: (tenantId: string, unitId: string) => ['tenant', tenantId, 'matrix', 'unit', unitId] as const,
  /**
   * Risici (Fase 6, 05 §13.2): register, papirkurv, detalje, vurderingshistorik og kladder deler
   * præfiks, så livscyklusmutationer kan invalidere hele grenen (register, detalje, papirkurv).
   */
  risksRoot: (tenantId: string) => ['tenant', tenantId, 'risks'] as const,
  ownedRisks: (tenantId: string, unitId: string, params: object) =>
    ['tenant', tenantId, 'risks', 'owned', unitId, params] as const,
  trash: (tenantId: string, unitId: string) => ['tenant', tenantId, 'risks', 'trash', unitId] as const,
  risk: (tenantId: string, riskId: string) => ['tenant', tenantId, 'risks', 'detail', riskId] as const,
  assessments: (tenantId: string, riskId: string) => ['tenant', tenantId, 'risks', 'assessments', riskId] as const,
  assessmentDraft: (tenantId: string, riskId: string, unitId: string) =>
    ['tenant', tenantId, 'risks', 'assessment-draft', riskId, unitId] as const,
  /** Fase 7: tilknyttede risici, handlinger, opfølgning og dokumentlinks (samme præfiks). */
  linkedRisks: (tenantId: string, unitId: string, params: object) =>
    ['tenant', tenantId, 'risks', 'linked', unitId, params] as const,
  linkedAssessment: (tenantId: string, riskId: string, unitId: string) =>
    ['tenant', tenantId, 'risks', 'assessments', riskId, 'linked', unitId] as const,
  actions: (tenantId: string, riskId: string) => ['tenant', tenantId, 'risks', 'actions', riskId] as const,
  followUps: (tenantId: string, riskId: string) => ['tenant', tenantId, 'risks', 'follow-up', riskId] as const,
  documents: (tenantId: string, riskId: string) => ['tenant', tenantId, 'risks', 'documents', riskId] as const,
  /**
   * Fase 8 (05 §13.2, DSH-010): dashboardet ligger under risikopræfikset, så vurdering, status,
   * sletning/gendannelse og ejerskifte invaliderer det; handlinger og matrixpublicering
   * invaliderer `dashboardRoot` eksplicit.
   */
  dashboardRoot: (tenantId: string) => ['tenant', tenantId, 'risks', 'dashboard'] as const,
  dashboard: (tenantId: string, unitId: string, part: string, riskType?: string) =>
    ['tenant', tenantId, 'risks', 'dashboard', unitId, part, riskType ?? null] as const,
  auditRoot: (tenantId: string) => ['tenant', tenantId, 'audit'] as const,
  auditEvents: (tenantId: string, params: object) => ['tenant', tenantId, 'audit', params] as const,
  /** Fase 9: importpreview pr. batch (UX-014). */
  importBatch: (tenantId: string, batchId: string) => ['tenant', tenantId, 'import', batchId] as const,
};

export interface Session {
  isAuthenticated: boolean;
  me: MeContext | undefined;
  meLoading: boolean;
  meError: unknown;
  refetchMe(): void;
  /** Aktiv tenant – kun en selector; backend validerer medlemskab ved hvert kald (ORG-006). */
  activeTenant: TenantSummary | null;
  selectTenant(tenantId: string): void;
  /** Ryd tenantvalg og tenantcache (»Skift virksomhed«). */
  clearTenant(): void;
  /**
   * Aktiv enhed (UX-003, UX-A01) – kun en selector/hint. Adgang valideres af API'et ved hvert
   * kald; ID'et nulstilles ved tenantskift.
   */
  activeUnitId: string | null;
  setActiveUnit(unitId: string | null): void;
  setLanguage(language: Language): Promise<void>;
  languagePending: boolean;
  logout(): Promise<void>;
}

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error('SessionContext mangler');
  return session;
}

/** Fælles forespørgsel på `getMe` (tenantless, 05 §16.1 contract revision). */
export const ME_STALE_TIME = 5 * 60_000;
