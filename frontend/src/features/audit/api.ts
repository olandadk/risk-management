/**
 * Auditlog via den typed klient (04 tag Audit; UX-024, UX-013 Auditspor). Kun
 * virksomhedsadministrator; read-only (F8-08–F8-10).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';

export type AuditEvent = components['schemas']['AuditEvent'];

export interface AuditQuery {
  limit?: number;
  cursor?: string;
  objectType?: string;
  objectId?: string;
  from?: string;
  to?: string;
}

export function useAuditEvents(tenantId: string, query: AuditQuery, options: { enabled?: boolean } = {}) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.auditEvents(tenantId, query),
    enabled: Boolean(tenantId) && options.enabled !== false,
    placeholderData: keepPreviousData,
    queryFn: async () =>
      required(
        (
          await api.GET('/tenants/{tenantId}/audit-events', {
            params: { header: { 'X-Tenant-ID': tenantId }, path: { tenantId }, query },
          })
        ).data,
      ),
  });
}

/** `<input type="date">` → ISO date-time (UTC-dagsgrænse); `to` er eksklusiv (F8-08). */
export function dayStart(day: string): string {
  return `${day}T00:00:00Z`;
}

export function dayAfter(day: string): string {
  const next = new Date(`${day}T00:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  return next.toISOString();
}
