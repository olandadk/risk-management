/**
 * Dashboard via den typed klient (04 tag Dashboard; UX-004). Alle tal beregnes i API'et
 * (F8-02–F8-07); browseren filtrerer eller tæller aldrig risici lokalt (06 Fase 8).
 */
import { useQuery } from '@tanstack/react-query';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type DashboardSummary = components['schemas']['DashboardSummary'];
export type DashboardMatrix = components['schemas']['DashboardMatrix'];
export type MatrixRiskMarker = components['schemas']['MatrixRiskMarker'];
export type DashboardActionItem = components['schemas']['DashboardActionItem'];
export type DashboardReviewItem = components['schemas']['DashboardReviewItem'];
export type RiskType = components['schemas']['AssessmentType'];

/** DSH-004/DSH-005: Residual er standard. */
export const RISK_TYPES: readonly RiskType[] = ['INHERENT', 'RESIDUAL', 'TARGET'];
export const DEFAULT_RISK_TYPE: RiskType = 'RESIDUAL';

export interface DashboardUnit {
  unitType: UnitType;
  unitId: string;
}

function header(tenantId: string) {
  return { 'X-Tenant-ID': tenantId };
}

export function useDashboardSummary(tenantId: string, unit: DashboardUnit, riskType: RiskType) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.dashboard(tenantId, unit.unitId, 'summary', riskType),
    enabled: Boolean(tenantId),
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/dashboard/summary', {
            params: { header: header(tenantId), path: unit, query: { riskType } },
          })
        ).data,
      ),
  });
}

export function useDashboardMatrix(tenantId: string, unit: DashboardUnit, riskType: RiskType) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.dashboard(tenantId, unit.unitId, 'matrix', riskType),
    enabled: Boolean(tenantId),
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/dashboard/matrix', {
            params: { header: header(tenantId), path: unit, query: { riskType } },
          })
        ).data,
      ),
  });
}

export function useActionsDue(tenantId: string, unit: DashboardUnit) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.dashboard(tenantId, unit.unitId, 'actions-due'),
    enabled: Boolean(tenantId),
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/dashboard/actions-due', {
            params: { header: header(tenantId), path: unit },
          })
        ).data,
      ).items,
  });
}

export function useReviewsDue(tenantId: string, unit: DashboardUnit) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.dashboard(tenantId, unit.unitId, 'reviews-due'),
    enabled: Boolean(tenantId),
    queryFn: async () =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/dashboard/reviews-due', {
            params: { header: header(tenantId), path: unit },
          })
        ).data,
      ).items,
  });
}

/** Markører pr. celle (`P-I`), i API'ets rækkefølge (Risk ID). */
export function markersByCell(markers: MatrixRiskMarker[]): Map<string, MatrixRiskMarker[]> {
  const cells = new Map<string, MatrixRiskMarker[]>();
  for (const marker of markers) {
    const key = `${marker.probability}-${marker.impact}`;
    cells.set(key, [...(cells.get(key) ?? []), marker]);
  }
  return cells;
}

/** UX-004 KPI: aktive risici = statusfordeling uden Closed (DSH-011). */
export function activeRiskCount(summary: DashboardSummary): number {
  return summary.riskStatusDistribution.filter((s) => s.status !== 'CLOSED').reduce((n, s) => n + s.count, 0);
}

export function colorCount(summary: DashboardSummary, color: string): number {
  return summary.colorDistribution.find((c) => c.color === color)?.count ?? 0;
}
