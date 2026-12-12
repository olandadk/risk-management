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
