import { useQuery } from '@tanstack/react-query';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';

/** getTenant for den aktive tenant (alle aktive medlemmer, F3-04). */
export function useTenantConfig(tenantId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.tenantConfig(tenantId ?? ''),
    enabled: Boolean(tenantId),
    queryFn: async () =>
      (
        await api.GET('/tenants/{tenantId}', {
          params: { path: { tenantId: tenantId ?? '' }, header: { 'X-Tenant-ID': tenantId ?? '' } },
        })
      ).data,
  });
}
