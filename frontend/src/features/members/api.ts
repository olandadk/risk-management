/**
 * Tenant- og enhedsmedlemmer via den typed klient (04: listTenantMembers, createTenantMember,
 * updateTenantMember, anonymizeTenantUser, listUnitMembers, createUnitMember, updateUnitMember).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ifMatch } from '../../api/client';
import { fetchAllPages, PAGE_LIMIT, required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type TenantMember = components['schemas']['TenantMember'];
export type TenantMemberCreate = components['schemas']['TenantMemberCreate'];
export type TenantMemberUpdate = components['schemas']['TenantMemberUpdate'];
export type UnitMember = components['schemas']['UnitMember'];
export type UnitMemberCreate = components['schemas']['UnitMemberCreate'];
export type UnitMemberUpdate = components['schemas']['UnitMemberUpdate'];
export type TenantRole = components['schemas']['TenantRole'];
export type AnonymizationRequest = components['schemas']['AnonymizationRequest'];
export type UnitRole = components['schemas']['UnitRole'];

export const TENANT_ROLES: readonly TenantRole[] = ['TENANT_ADMIN', 'MEMBER'];
export const UNIT_ROLES: readonly UnitRole[] = ['UNIT_ADMIN', 'USER'];

/** listTenantMembers – tenantadmin og enhedsadministratorer (F4-05); ellers 403. */
export function useTenantMembers(tenantId: string | undefined, options: { enabled?: boolean } = {}) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.tenantMembers(tenantId ?? ''),
    enabled: Boolean(tenantId) && (options.enabled ?? true),
    queryFn: async () =>
      fetchAllPages(async (cursor) =>
        required(
          (
            await api.GET('/tenants/{tenantId}/members', {
              params: {
                header: { 'X-Tenant-ID': tenantId ?? '' },
                path: { tenantId: tenantId ?? '' },
                query: { limit: PAGE_LIMIT, cursor },
              },
            })
          ).data,
        ),
      ),
  });
}

export function useCreateTenantMember(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: TenantMemberCreate; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/tenants/{tenantId}/members', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: { tenantId } },
            body,
          })
        ).data,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.tenantMembers(tenantId) }),
  });
}

export function useUpdateTenantMember(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ member, body }: { member: TenantMember; body: TenantMemberUpdate }) =>
      required(
        (
          await api.PATCH('/tenants/{tenantId}/members/{memberId}', {
            params: {
              header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(member.version) },
              path: { tenantId, memberId: member.id },
            },
            body,
          })
        ).data,
      ),
    // Medlemskabsændringer påvirker også enhedsmedlemslister (aktiv-status).
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.tenantRoot }),
  });
}

/**
 * anonymizeTenantUser (Fase 12, UX-018, IAM-014): irreversibel. Kun virksomhedsadministrator;
 * 409 ved allerede anonymiseret profil eller sidste aktive administrator (F12-01).
 * Navnet kan optræde overalt (ejere, vurderinger, handlinger, audit), så hele tenantgrenen
 * invalideres.
 */
export function useAnonymizeTenantUser(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      userId,
      body,
      idempotencyKey,
    }: {
      userId: string;
      body: AnonymizationRequest;
      idempotencyKey: string;
    }) =>
      required(
        (
          await api.POST('/tenants/{tenantId}/users/{userId}/anonymize', {
            params: { header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey }, path: { tenantId, userId } },
            body,
          })
        ).data,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [...queryKeys.tenantRoot, tenantId] }),
  });
}

export function useUnitMembers(tenantId: string | undefined, unitType: UnitType | undefined, unitId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.unitMembers(tenantId ?? '', unitId ?? ''),
    enabled: Boolean(tenantId && unitType && unitId),
    queryFn: async () =>
      fetchAllPages(async (cursor) =>
        required(
          (
            await api.GET('/units/{unitType}/{unitId}/members', {
              params: {
                header: { 'X-Tenant-ID': tenantId ?? '' },
                path: { unitType: unitType ?? 'PROJECT', unitId: unitId ?? '' },
                query: { limit: PAGE_LIMIT, cursor },
              },
            })
          ).data,
        ),
      ),
  });
}

export function useCreateUnitMember(tenantId: string, unitType: UnitType, unitId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: UnitMemberCreate; idempotencyKey: string }) =>
      required(
        (
          await api.POST('/units/{unitType}/{unitId}/members', {
            params: {
              header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey },
              path: { unitType, unitId },
            },
            body,
          })
        ).data,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.unitMembers(tenantId, unitId) }),
  });
}

export function useUpdateUnitMember(tenantId: string, unitType: UnitType, unitId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ member, body }: { member: UnitMember; body: UnitMemberUpdate }) =>
      required(
        (
          await api.PATCH('/units/{unitType}/{unitId}/members/{memberId}', {
            params: {
              header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(member.version) },
              path: { unitType, unitId, memberId: member.id },
            },
            body,
          })
        ).data,
      ),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.unitMembers(tenantId, unitId) });
      // Fjernet adgang kan ændre, hvilke enheder brugeren selv ser (05 §3.2).
      void queryClient.invalidateQueries({ queryKey: queryKeys.units(tenantId) });
    },
  });
}
