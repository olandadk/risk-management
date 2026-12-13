/**
 * Vurderinger og vurderingskladder via den typed klient (04 tag Assessments; ASM-001–ASM-011).
 * Score vises live som P×I, men farven slås altid op i den gældende matrixcelle (UX-A14).
 * En gemt vurdering er en ny, uforanderlig version (UX-A15).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ifMatch } from '../../api/client';
import { fetchAllPages, PAGE_LIMIT, required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { ApiProblemError } from '../../api/problem';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type Assessment = components['schemas']['Assessment'];
export type AssessmentCreate = components['schemas']['AssessmentCreate'];
export type AssessmentDraft = components['schemas']['AssessmentDraft'];
export type AssessmentDraftUpsert = components['schemas']['AssessmentDraftUpsert'];
export type PartialRating = components['schemas']['PartialRatingInput'];
export type RatingInput = components['schemas']['RatingInput'];
export type LinkedUnitAssessment = components['schemas']['LinkedUnitAssessment'];

/** Vurderingsenheden: ejerenheden (`saveRiskAssessment`) eller en tilknyttet enhed (Fase 7). */
export interface AssessmentUnit {
  unitType: UnitType;
  unitId: string;
  linked: boolean;
}

function isNotFound(error: unknown): boolean {
  return error instanceof ApiProblemError && error.kind === 'notFound';
}

export function useAssessmentHistory(tenantId: string, riskId: string) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.assessments(tenantId, riskId),
    enabled: Boolean(tenantId && riskId),
    queryFn: async () =>
      fetchAllPages(async (cursor) =>
        required(
          (
            await api.GET('/risks/{riskId}/assessments', {
              params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId }, query: { limit: PAGE_LIMIT, cursor } },
            })
          ).data,
        ),
      ),
  });
}

/** Seneste gemte version for enheden; `null` = endnu ikke vurderet (404). */
export function useCurrentAssessment(tenantId: string, riskId: string, unitType: UnitType, unitId: string) {
  const { api } = useServices();
  return useQuery({
    queryKey: [...queryKeys.assessments(tenantId, riskId), 'current', unitId],
    enabled: Boolean(tenantId && riskId && unitId),
    queryFn: async (): Promise<Assessment | null> => {
      try {
        return required(
          (
            await api.GET('/risks/{riskId}/assessments/current', {
              params: {
                header: { 'X-Tenant-ID': tenantId },
                path: { riskId },
                query: { assessmentUnitType: unitType, assessmentUnitId: unitId },
              },
            })
          ).data,
        );
      } catch (error) {
        if (isNotFound(error)) return null;
        throw error;
      }
    },
  });
}

/** Enhedens vurderingskladde; `null` = ingen kladde (404). */
export function useAssessmentDraft(tenantId: string, riskId: string, unitId: string) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.assessmentDraft(tenantId, riskId, unitId),
    enabled: Boolean(tenantId && riskId && unitId),
    queryFn: async (): Promise<AssessmentDraft | null> => {
      try {
        return required(
          (
            await api.GET('/risks/{riskId}/assessment-drafts', {
              params: { header: { 'X-Tenant-ID': tenantId }, path: { riskId }, query: { unitId } },
            })
          ).data,
        );
      } catch (error) {
        if (isNotFound(error)) return null;
        throw error;
      }
    },
  });
}

/**
 * LNK-010 (F7-08): den tilknyttede enheds egen vurdering eller `NOT_ASSESSED`. Ejerens vurdering
 * kopieres aldrig.
 */
export function useLinkedAssessment(tenantId: string, riskId: string, unitType: UnitType, unitId: string, enabled = true) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.linkedAssessment(tenantId, riskId, unitId),
    enabled: Boolean(enabled && tenantId && riskId && unitId),
    queryFn: async (): Promise<LinkedUnitAssessment> =>
      required(
        (
          await api.GET('/units/{unitType}/{unitId}/linked-risks/{riskId}/assessment', {
            params: { header: { 'X-Tenant-ID': tenantId }, path: { unitType, unitId, riskId } },
          })
        ).data,
      ),
  });
}

/** Seneste gemte vurdering for vurderingsenheden (ejer eller tilknyttet); `null` = ingen. */
export function useUnitAssessment(tenantId: string, riskId: string, unit: AssessmentUnit) {
  const owner = useCurrentAssessment(unit.linked ? '' : tenantId, riskId, unit.unitType, unit.unitId);
  const linked = useLinkedAssessment(tenantId, riskId, unit.unitType, unit.unitId, unit.linked);
  if (!unit.linked) return owner;
  return { ...linked, data: linked.data === undefined ? undefined : (linked.data.assessment ?? null) };
}

export function useSaveAssessment(tenantId: string, riskId: string, linked = false) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: AssessmentCreate; idempotencyKey: string }): Promise<unknown> => {
      const header = { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey };
      if (linked) {
        const path = { unitType: body.assessmentUnitType, unitId: body.assessmentUnitId, riskId };
        return required(
          (await api.POST('/units/{unitType}/{unitId}/linked-risks/{riskId}/assessment', { params: { header, path }, body })).data,
        );
      }
      return required((await api.POST('/risks/{riskId}/assessments', { params: { header, path: { riskId } }, body })).data);
    },
    // 05 §13.2: gemt vurdering → detalje, historik og register.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.risksRoot(tenantId) }),
  });
}

export function useUpsertAssessmentDraft(tenantId: string, riskId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ version, body }: { version: number | null; body: AssessmentDraftUpsert }) =>
      required(
        (
          await api.PUT('/risks/{riskId}/assessment-drafts', {
            params: {
              // `*` kun ved første oprettelse (04 beskrivelse, F6-12).
              header: { 'X-Tenant-ID': tenantId, 'If-Match': version === null ? '*' : ifMatch(version) },
              path: { riskId },
            },
            body,
          })
        ).data,
      ),
    onSettled: (_data, _error, { body }) =>
      queryClient.invalidateQueries({ queryKey: queryKeys.assessmentDraft(tenantId, riskId, body.unitId) }),
  });
}

export function useDeleteAssessmentDraft(tenantId: string, riskId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ draft }: { draft: AssessmentDraft }) =>
      required(
        (
          await api.DELETE('/risks/{riskId}/assessment-drafts', {
            params: {
              header: { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(draft.version) },
              path: { riskId },
              query: { unitId: draft.unitId },
            },
          })
        ).data,
      ),
    onSettled: (_data, _error, { draft }) =>
      queryClient.invalidateQueries({ queryKey: queryKeys.assessmentDraft(tenantId, riskId, draft.unitId) }),
  });
}
