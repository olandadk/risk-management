/**
 * Risk Objectives og risikokategorier via den typed klient (04 tag Catalogs).
 * Fælles lister: listTenantObjectives/listTenantCategories; enhedslister returnerer fælles +
 * lokale elementer (F5-06). Ingen sletning – kun deaktivering (OBJ-006, CAT-006).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ifMatch } from '../../api/client';
import { fetchAllPages, PAGE_LIMIT, required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type RiskObjective = components['schemas']['RiskObjective'];
export type RiskCategory = components['schemas']['RiskCategory'];
export type CatalogItem = RiskObjective & Partial<Pick<RiskCategory, 'parentTenantCategoryId'>>;
export type CatalogKind = 'objectives' | 'categories';

export type CatalogScope = { type: 'tenant' } | { type: 'unit'; unitType: UnitType; unitId: string };

export interface CatalogInput {
  name: string;
  description: string | null;
  parentTenantCategoryId?: string | null;
}

export interface CatalogChanges {
  name?: string;
  description?: string | null;
  isActive?: boolean;
  parentTenantCategoryId?: string | null;
}

function scopeKey(scope: CatalogScope): string {
  return scope.type === 'tenant' ? 'tenant' : scope.unitId;
}

export function useCatalog(
  tenantId: string | undefined,
  kind: CatalogKind,
  scope: CatalogScope,
  options: { enabled?: boolean } = {},
) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.catalog(tenantId ?? '', kind, scopeKey(scope)),
    enabled: Boolean(tenantId) && options.enabled !== false,
    queryFn: async (): Promise<CatalogItem[]> => {
      const header = { 'X-Tenant-ID': tenantId ?? '' };
      return fetchAllPages(async (cursor) => {
        const query = { limit: PAGE_LIMIT, cursor };
        if (scope.type === 'tenant') {
          const path = { tenantId: tenantId ?? '' };
          return kind === 'objectives'
            ? required((await api.GET('/tenants/{tenantId}/risk-objectives', { params: { header, path, query } })).data)
            : required((await api.GET('/tenants/{tenantId}/risk-categories', { params: { header, path, query } })).data);
        }
        const path = { unitType: scope.unitType, unitId: scope.unitId };
        return kind === 'objectives'
          ? required((await api.GET('/units/{unitType}/{unitId}/risk-objectives', { params: { header, path, query } })).data)
          : required((await api.GET('/units/{unitType}/{unitId}/risk-categories', { params: { header, path, query } })).data);
      });
    },
  });
}

export function useCreateCatalogItem(tenantId: string, kind: CatalogKind, scope: CatalogScope) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: CatalogInput; idempotencyKey: string }): Promise<CatalogItem> => {
      const header = { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey };
      const objective = { name: body.name, description: body.description };
      if (scope.type === 'tenant') {
        const path = { tenantId };
        return kind === 'objectives'
          ? required((await api.POST('/tenants/{tenantId}/risk-objectives', { params: { header, path }, body: objective })).data)
          : required((await api.POST('/tenants/{tenantId}/risk-categories', { params: { header, path }, body: objective })).data);
      }
      const path = { unitType: scope.unitType, unitId: scope.unitId };
      return kind === 'objectives'
        ? required((await api.POST('/units/{unitType}/{unitId}/risk-objectives', { params: { header, path }, body: objective })).data)
        : required(
            (
              await api.POST('/units/{unitType}/{unitId}/risk-categories', {
                params: { header, path },
                body: { ...objective, parentTenantCategoryId: body.parentTenantCategoryId ?? null },
              })
            ).data,
          );
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.catalogRoot(tenantId) }),
  });
}

export function useUpdateCatalogItem(tenantId: string, kind: CatalogKind) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ item, body }: { item: CatalogItem; body: CatalogChanges }): Promise<CatalogItem> => {
      const header = { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(item.version) };
      if (kind === 'objectives') {
        // CatalogUpdate har ikke parentTenantCategoryId (kun RiskCategoryUpdate).
        const objective = { name: body.name, description: body.description, isActive: body.isActive };
        return required(
          (await api.PATCH('/risk-objectives/{objectiveId}', { params: { header, path: { objectiveId: item.id } }, body: objective }))
            .data,
        );
      }
      return required(
        (await api.PATCH('/risk-categories/{categoryId}', { params: { header, path: { categoryId: item.id } }, body })).data,
      );
    },
    // Også ved 412, så »Genindlæs seneste version« viser nyeste data (05 §6.5).
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.catalogRoot(tenantId) }),
  });
}
