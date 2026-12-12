import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useServices } from '../app/services';
import type { Language } from '../i18n';
import { ME_STALE_TIME, queryKeys, SessionContext, type Session } from './session';

/**
 * Hint om senest valgte tenant i denne browserfane. Aldrig autoritativt (UX-002): værdien
 * bruges kun, hvis `getMe` stadig returnerer tenanten, og backend validerer hvert kald.
 */
const TENANT_HINT_KEY = 'risk.activeTenantId';

function readHint(): string | null {
  try {
    return sessionStorage.getItem(TENANT_HINT_KEY);
  } catch {
    return null;
  }
}

function writeHint(tenantId: string | null): void {
  try {
    if (tenantId) sessionStorage.setItem(TENANT_HINT_KEY, tenantId);
    else sessionStorage.removeItem(TENANT_HINT_KEY);
  } catch {
    // Storage utilgængelig: tenantvalg gælder kun i hukommelsen.
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const { api, auth } = useServices();
  const queryClient = useQueryClient();
  const { i18n } = useTranslation();
  const isAuthenticated = auth.isAuthenticated();
  const [selectedTenantId, setSelectedTenantId] = useState<string | null>(readHint);

  const meQuery = useQuery({
    queryKey: queryKeys.me,
    queryFn: async () => (await api.GET('/me')).data,
    enabled: isAuthenticated,
    staleTime: ME_STALE_TIME,
  });
  const me = meQuery.data;

  // Profilsprog fra getMe overtager efter login (F1-03 → MeContext.preferredLanguage).
  const preferredLanguage = me?.preferredLanguage;
  useEffect(() => {
    if (preferredLanguage && i18n.resolvedLanguage !== preferredLanguage) {
      void i18n.changeLanguage(preferredLanguage);
    }
  }, [preferredLanguage, i18n]);

  const activeTenant = useMemo(() => {
    const tenants = me?.tenants ?? [];
    const chosen = tenants.find((t) => t.id === selectedTenantId);
    if (chosen) return chosen;
    // UX-001 pkt. 5: én profil → fortsæt direkte.
    return tenants.length === 1 ? (tenants[0] ?? null) : null;
  }, [me, selectedTenantId]);

  const dropTenantCache = useCallback(() => {
    queryClient.removeQueries({ queryKey: queryKeys.tenantRoot });
  }, [queryClient]);

  const selectTenant = useCallback(
    (tenantId: string) => {
      if (tenantId !== activeTenant?.id) dropTenantCache(); // UX-A02
      setSelectedTenantId(tenantId);
      writeHint(tenantId);
    },
    [activeTenant, dropTenantCache],
  );

  const clearTenant = useCallback(() => {
    dropTenantCache();
    setSelectedTenantId(null);
    writeHint(null);
  }, [dropTenantCache]);

  const languageMutation = useMutation({
    mutationFn: async (language: Language) =>
      (await api.PATCH('/me/preferences', { body: { preferredLanguage: language } })).data,
    onSuccess: (data) => {
      if (data) queryClient.setQueryData(queryKeys.me, data);
    },
  });

  const { mutateAsync: saveLanguage } = languageMutation;
  const setLanguage = useCallback(
    async (language: Language) => {
      if (isAuthenticated && me) {
        // Logget ind: profilen er autoritativ (I18N-003). Sproget skifter, når getMe-cachen er
        // opdateret med svaret (effekten ovenfor); fejler gem, bevares det gemte sprog.
        await saveLanguage(language);
        return;
      }
      await i18n.changeLanguage(language); // før login: kun systemtekst (F1-03)
    },
    [i18n, isAuthenticated, me, saveLanguage],
  );

  const logout = useCallback(async () => {
    queryClient.clear(); // 05 §15: ryd tenantfølsom cache ved logout
    setSelectedTenantId(null);
    writeHint(null);
    await auth.logout();
  }, [auth, queryClient]);

  const session: Session = {
    isAuthenticated,
    me,
    meLoading: meQuery.isPending && isAuthenticated,
    meError: meQuery.error,
    refetchMe: () => void meQuery.refetch(),
    activeTenant,
    selectTenant,
    clearTenant,
    setLanguage,
    languagePending: languageMutation.isPending,
    logout,
  };
  return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>;
}
