/**
 * Opfølgningslog (04 tag Follow-up; 01 §12.2) og eksterne dokumentlinks (04 tag Documents;
 * 01 §13). En logpost ændrer aldrig status eller vurdering (FOL-010). Dokumenter lagres ikke i
 * appen; kun HTTPS-links (DOC-002). `deleteDocumentLink` har ingen `If-Match` (CLAUDE.md §3).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchAllPages, PAGE_LIMIT, required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';

export type FollowUpEntry = components['schemas']['FollowUpEntry'];
export type FollowUpType = components['schemas']['FollowUpType'];
export type DocumentLink = components['schemas']['DocumentLink'];
export type DocumentLinkInput = components['schemas']['DocumentLinkInput'];

export const FOLLOW_UP_TYPES: readonly FollowUpType[] = ['OBSERVATION', 'DECISION', 'STATUS_UPDATE', 'FOLLOW_UP', 'COMMENT'];

/** Klientvalidering af URL (UX-012). API'et validerer igen (F7-07). */
export function isHttpsUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return url.protocol === 'https:' && Boolean(url.hostname) && !url.username && !url.password;
  } catch {
    return false;
  }
}

/** UX-012: vis domænet tydeligt, så brugeren ser, hvor linket fører hen. */
export function domainOf(value: string): string {
  try {
    return new URL(value).hostname;
  } catch {
    return value;
  }
}

export function useFollowUps(tenantId: string, riskId: string) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.followUps(tenantId, riskId),
    enabled: Boolean(tenantId && riskId),
    queryFn: async () =>
      fetchAllPages(async (cursor) =>
        required(
          (
            await api.GET('/risks/{riskId}/follow-up-entries', {
              params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId }, query: { limit: PAGE_LIMIT, cursor } },
            })
          ).data,
        ),
      ),
  });
}

export function useCreateFollowUp(tenantId: string, riskId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ entryType, text, idempotencyKey }: { entryType: FollowUpType; text: string; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/risks/{riskId}/follow-up-entries', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: { riskId } },
            body: { entryType, text },
          })
        ).data,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.followUps(tenantId, riskId) }),
  });
}

export function useDocumentLinks(tenantId: string, riskId: string) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.documents(tenantId, riskId),
    enabled: Boolean(tenantId && riskId),
    queryFn: async () =>
      fetchAllPages(async (cursor) =>
        required(
          (
            await api.GET('/risks/{riskId}/document-links', {
              params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId }, query: { limit: PAGE_LIMIT, cursor } },
            })
          ).data,
        ),
      ),
  });
}

export function useCreateDocumentLink(tenantId: string, riskId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: DocumentLinkInput; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/risks/{riskId}/document-links', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: { riskId } },
            body,
          })
        ).data,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.documents(tenantId, riskId) }),
  });
}

export function useDeleteDocumentLink(tenantId: string, riskId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ link }: { link: DocumentLink }) => {
      await api.DELETE('/risks/{riskId}/document-links/{documentLinkId}', {
        params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId, documentLinkId: link.id } },
      });
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.documents(tenantId, riskId) }),
  });
}
