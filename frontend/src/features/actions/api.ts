/**
 * Mitigerende handlinger via den typed klient (04 tag Actions; 01 §11; F7-05).
 * POST sender `Idempotency-Key`, PATCH sender `If-Match` (ADR-0001). En handling ændrer aldrig
 * en vurdering (ACT-006); efter mutation invalideres kun handlingslisten og registret.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ifMatch } from '../../api/client';
import { fetchAllPages, PAGE_LIMIT, required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';

export type MitigatingAction = components['schemas']['MitigatingAction'];
export type MitigatingActionInput = components['schemas']['MitigatingActionInput'];
export type MitigatingActionUpdate = components['schemas']['MitigatingActionUpdate'];
export type ActionStatus = components['schemas']['ActionStatus'];
export type ActionScope = components['schemas']['ActionScope'];

export const ACTION_STATUSES: readonly ActionStatus[] = ['NOT_STARTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'];

/** UX-010: Completed og Cancelled markeres aldrig som overskredet. */
export function isActionOverdue(action: Pick<MitigatingAction, 'status' | 'deadline'>, today: string): boolean {
  return (action.status === 'NOT_STARTED' || action.status === 'IN_PROGRESS') && action.deadline < today;
}

/**
 * F7-12: Target kan bygge på fælles handlinger og vurderingsenhedens egne lokale handlinger.
 * Aflyste handlinger tilbydes ikke. Serveren validerer igen (F6-13).
 */
export function targetCandidates(actions: MitigatingAction[], unitId: string): MitigatingAction[] {
  return actions.filter(
    (a) => a.status !== 'CANCELLED' && (a.scope === 'COMMON' || (a.scope === 'LOCAL' && a.localUnitId === unitId)),
  );
}

export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export function useActions(tenantId: string, riskId: string) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.actions(tenantId, riskId),
    enabled: Boolean(tenantId && riskId),
    queryFn: async () =>
      fetchAllPages(async (cursor) =>
        required(
          (
            await api.GET('/risks/{riskId}/actions', {
              params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId }, query: { limit: PAGE_LIMIT, cursor } },
            })
          ).data,
        ),
      ),
  });
}

function useInvalidate(tenantId: string, riskId: string) {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: queryKeys.actions(tenantId, riskId) }),
      // 05 §13.2: handling → dashboarddeadline/-status.
      queryClient.invalidateQueries({ queryKey: queryKeys.dashboardRoot(tenantId) }),
    ]);
}

export function useCreateAction(tenantId: string, riskId: string) {
  const { api } = useServices();
  const invalidate = useInvalidate(tenantId, riskId);
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: MitigatingActionInput; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/risks/{riskId}/actions', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: { riskId } },
            body,
          })
        ).data,
      ),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateAction(tenantId: string, riskId: string) {
  const { api } = useServices();
  const invalidate = useInvalidate(tenantId, riskId);
  return useMutation({
    mutationFn: async ({ action, body }: { action: Pick<MitigatingAction, 'id' | 'version'>; body: MitigatingActionUpdate }) =>
      required(
        (
          await api.PATCH('/actions/{actionId}', {
            params: { header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(action.version) }, path: { actionId: action.id } },
            body,
          })
        ).data,
      ),
    // Også ved 412, så »Genindlæs seneste version« viser nyeste data (05 §6.5).
    onSettled: () => invalidate(),
  });
}
