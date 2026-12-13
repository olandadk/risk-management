/**
 * Risikomatrice via den typed klient (04 tag Matrices). Farven pr. celle kommer altid fra
 * API'et (MAT-007, UX-A14); frontend udleder aldrig farve af score.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type MatrixVersion = components['schemas']['MatrixVersion'];
export type MatrixLevel = components['schemas']['MatrixLevel'];
export type MatrixCell = components['schemas']['MatrixCell'];
export type RiskColor = components['schemas']['RiskColor'];
export type MatrixVersionCreate = components['schemas']['MatrixVersionCreate'];

export const RISK_COLORS: readonly RiskColor[] = ['GREEN', 'YELLOW', 'ORANGE', 'RED'];
export const LEVELS = [1, 2, 3, 4, 5] as const;

export function useTenantMatrix(tenantId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.tenantMatrix(tenantId ?? ''),
    enabled: Boolean(tenantId),
    queryFn: async () =>
      required(
        (
          await api.GET('/tenants/{tenantId}/matrix', {
            params: { header: { 'X-Tenant-ID': tenantId ?? '' }, path: { tenantId: tenantId ?? '' } },
          })
        ).data,
      ),
  });
}

export function useUnitMatrix(tenantId: string | undefined, unitType: UnitType | undefined, unitId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.unitMatrix(tenantId ?? '', unitId ?? ''),
    enabled: Boolean(tenantId && unitType && unitId),
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/matrix', {
            params: {
              header: { 'X-Tenant-ID': tenantId ?? '' },
              path: { unitType: unitType ?? 'PROJECT', unitId: unitId ?? '' },
            },
          })
        ).data,
      ),
  });
}

/** MatrixVersion → MatrixVersionCreate (uden readOnly `score`). */
export function toCreate(matrix: Pick<MatrixVersion, 'probabilityLevels' | 'impactLevels' | 'cells'>): MatrixVersionCreate {
  return {
    probabilityLevels: matrix.probabilityLevels,
    impactLevels: matrix.impactLevels,
    cells: matrix.cells.map(({ probability, impact, color }) => ({ probability, impact, color })) as MatrixCell[],
  };
}

export function usePublishTenantMatrix(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: MatrixVersionCreate; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/tenants/{tenantId}/matrix', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: { tenantId } },
            body,
          })
        ).data,
      ),
    // Matrixpublicering → matrix, dashboard og aktuelle risikofarver (05 §13.2).
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.matrixRoot(tenantId) }),
        // Aktuelle farver i register, detalje og dashboard (DSH-010, MAT-021).
        queryClient.invalidateQueries({ queryKey: queryKeys.risksRoot(tenantId) }),
      ]),
  });
}

export type UnitMatrixCommand =
  | { mode: 'CREATE_LOCAL_COPY'; matrix?: MatrixVersionCreate }
  | { mode: 'RETURN_TO_TENANT_DEFAULT' };

export function useChangeUnitMatrix(tenantId: string, unitType: UnitType, unitId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ command, idempotencyKey }: { command: UnitMatrixCommand; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/units/{unitType}/{unitId}/matrix', {
            params: {
              header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey },
              path: { unitType, unitId },
            },
            body: command.mode === 'CREATE_LOCAL_COPY' ? { mode: command.mode, matrix: command.matrix ?? null } : command,
          })
        ).data,
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.unitMatrix(tenantId, unitId), data);
      void queryClient.invalidateQueries({ queryKey: queryKeys.unitMatrix(tenantId, unitId) });
      // Lokal matrix ændrer enhedens aktuelle farver (DSH-010, MAT-021).
      void queryClient.invalidateQueries({ queryKey: queryKeys.risksRoot(tenantId) });
    },
  });
}
