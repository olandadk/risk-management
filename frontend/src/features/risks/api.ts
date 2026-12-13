/**
 * Risici via den typed klient (04 tag Risks; 06 §6 Fase 6). Risk ID, status, aktivering og
 * farver afgøres altid af API'et; klienten sender kun brugerens input (06 §3.2).
 *
 * Mutationer: POST sender `Idempotency-Key` (pr. brugerhandling) og livscyklus-POST samt
 * PATCH/DELETE `If-Match` (ADR-0001). Efter mutation invalideres hele risikogrenen (05 §13.2:
 * detalje, register, papirkurv og historik).
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ifMatch } from '../../api/client';
import { required } from '../../api/forms';
import type { components, operations } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type RiskSummary = components['schemas']['RiskSummary'];
export type RiskDetail = components['schemas']['RiskDetail'];
export type RiskStatus = components['schemas']['RiskStatus'];
export type RiskCreate = components['schemas']['RiskCreate'];
export type RiskUpdate = components['schemas']['RiskUpdate'];
export type Rating = components['schemas']['Rating'];
export type PageMeta = components['schemas']['PageMeta'];
export type RegisterQuery = NonNullable<operations['listOwnedRisks']['parameters']['query']>;
export type RegisterSort = NonNullable<RegisterQuery['sort']>;
export type ActiveStatus = components['schemas']['RiskStatusChange']['status'];

export const RISK_STATUSES: readonly RiskStatus[] = ['DRAFT', 'OPEN', 'MITIGATING', 'ACCEPTED', 'CLOSED'];
export const ACTIVE_STATUSES: readonly ActiveStatus[] = ['OPEN', 'MITIGATING', 'ACCEPTED'];

export interface UnitScope {
  unitType: UnitType;
  unitId: string;
}

export function useOwnedRisks(tenantId: string, unit: UnitScope, query: RegisterQuery) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.ownedRisks(tenantId, unit.unitId, query),
    enabled: Boolean(tenantId),
    placeholderData: keepPreviousData,
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/risks', {
            params: { header: { 'X-Tenant-ID': tenantId }, path: unit, query },
          })
        ).data,
      ),
  });
}

export function useDeletedRisks(tenantId: string, unit: UnitScope, cursor: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: [...queryKeys.trash(tenantId, unit.unitId), cursor ?? ''],
    enabled: Boolean(tenantId),
    placeholderData: keepPreviousData,
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/trash', {
            params: { header: { 'X-Tenant-ID': tenantId }, path: unit, query: { limit: 50, cursor } },
          })
        ).data,
      ),
  });
}

export function useRisk(tenantId: string, riskId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.risk(tenantId, riskId ?? ''),
    enabled: Boolean(tenantId && riskId),
    queryFn: async () =>
      required(
        (
          await api.GET('/risks/{riskId}', {
            params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId: riskId ?? '' } },
          })
        ).data,
      ),
  });
}

function useInvalidateRisks(tenantId: string) {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.risksRoot(tenantId) });
}

export function useCreateRiskDraft(tenantId: string, unit: UnitScope) {
  const { api } = useServices();
  const invalidate = useInvalidateRisks(tenantId);
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: RiskCreate; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/units/{unitType}/{unitId}/risks', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: unit },
            body,
          })
        ).data,
      ),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateRisk(tenantId: string) {
  const { api } = useServices();
  const invalidate = useInvalidateRisks(tenantId);
  return useMutation({
    mutationFn: async ({ risk, body }: { risk: RiskDetail; body: RiskUpdate }) =>
      required(
        (
          await api.PATCH('/risks/{riskId}', {
            params: { header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(risk.version) }, path: { riskId: risk.id } },
            body,
          })
        ).data,
      ),
    // Også ved 412, så »Genindlæs seneste version« viser nyeste data (05 §6.5).
    onSettled: () => invalidate(),
  });
}

export type LifecycleCommand =
  | { kind: 'activate' }
  | { kind: 'status'; status: ActiveStatus; reason: string | null }
  | { kind: 'close'; reason: string; closedOn: string | null }
  | { kind: 'reopen' }
  | { kind: 'restore' };

/** Livscyklus (RSK-010, RSK-028–RSK-033, DEL-004): activate/status/close/reopen/restore. */
export function useRiskLifecycle(tenantId: string) {
  const { api } = useServices();
  const invalidate = useInvalidateRisks(tenantId);
  return useMutation({
    mutationFn: async ({
      risk,
      command,
      idempotencyKey,
    }: {
      risk: Pick<RiskDetail, 'id' | 'version'>;
      command: LifecycleCommand;
      idempotencyKey: string;
    }): Promise<RiskDetail> => {
      const header = { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(risk.version), 'Idempotency-Key': idempotencyKey };
      const path = { riskId: risk.id };
      switch (command.kind) {
        case 'activate':
          return required((await api.POST('/risks/{riskId}/activate', { params: { header, path } })).data);
        case 'status':
          return required(
            (
              await api.POST('/risks/{riskId}/status', {
                params: { header, path },
                body: { status: command.status, reason: command.reason },
              })
            ).data,
          );
        case 'close':
          return required(
            (
              await api.POST('/risks/{riskId}/close', {
                params: { header, path },
                body: { reason: command.reason, closedOn: command.closedOn },
              })
            ).data,
          );
        case 'reopen':
          return required((await api.POST('/risks/{riskId}/reopen', { params: { header, path } })).data);
        case 'restore':
          return required((await api.POST('/risks/{riskId}/restore', { params: { header, path } })).data);
      }
    },
    onSettled: () => invalidate(),
  });
}

export function useSoftDeleteRisk(tenantId: string) {
  const { api } = useServices();
  const invalidate = useInvalidateRisks(tenantId);
  return useMutation({
    mutationFn: async ({ risk, reason }: { risk: Pick<RiskSummary, 'id' | 'version'>; reason: string }) => {
      await api.DELETE('/risks/{riskId}', {
        params: { header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(risk.version) }, path: { riskId: risk.id } },
        body: { reason },
      });
    },
    onSettled: () => invalidate(),
  });
}
