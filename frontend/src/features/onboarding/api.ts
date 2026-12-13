/**
 * Opsætningsguiden (UX-022) via den typed klient: `updateTenant` (trin 1) og
 * `completeTenantOnboarding` (afslut/spring over). Matrix- og katalogtrin genbruger Fase 5's hooks.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ifMatch } from '../../api/client';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';

type Tenant = components['schemas']['Tenant'];

export const ONBOARDING_STEPS = [
  'tenant',
  'probabilityLevels',
  'impactLevels',
  'colors',
  'categories',
  'objectives',
  'summary',
] as const;
export type OnboardingStep = (typeof ONBOARDING_STEPS)[number];

/** `?step=1..7` → trinindeks (0-baseret); ugyldige værdier giver første trin (F11-04). */
export function stepIndex(raw: string | null): number {
  const value = Number(raw);
  return Number.isInteger(value) && value >= 1 && value <= ONBOARDING_STEPS.length ? value - 1 : 0;
}

export function useUpdateTenantName(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ tenant, name }: { tenant: Tenant; name: string }): Promise<Tenant> =>
      required(
        (
          await api.PATCH('/tenants/{tenantId}', {
            params: {
              path: { tenantId },
              header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(tenant.version) },
            },
            body: { name },
          })
        ).data,
      ),
    onSuccess: (data) => queryClient.setQueryData(queryKeys.tenantConfig(tenantId), data),
    // Også ved 412 (05 §6.5). Tenantnavnet i topbjælken kommer fra getMe (TenantSummary).
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.tenantConfig(tenantId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.me }),
      ]),
  });
}

export function useCompleteOnboarding(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ skipped, idempotencyKey }: { skipped: boolean; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/tenants/{tenantId}/onboarding/complete', {
            params: { path: { tenantId }, header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey } },
            body: { skipped },
          })
        ).data,
      ),
    // `tenants.row_version` øges (F11-02), så `Tenant.version` til If-Match skal genhentes.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.tenantConfig(tenantId) }),
  });
}
