/**
 * Programmer og projekter via den typed klient (04: listPrograms, listProjects, createProgram,
 * createProject, updateProgram, updateProject). Ingen parallelle domænemodeller (05 §13.1).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchAllPages, PAGE_LIMIT, required } from '../../api/forms';
import { ifMatch } from '../../api/client';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';

export type Program = components['schemas']['Program'];
export type Project = components['schemas']['Project'];
export type ProgramCreate = components['schemas']['ProgramCreate'];
export type ProjectCreate = components['schemas']['ProjectCreate'];
export type ProgramUpdate = components['schemas']['ProgramUpdate'];
export type ProjectUpdate = components['schemas']['ProjectUpdate'];
export type UnitType = components['schemas']['UnitType'];
export type Unit = Program | Project;

export interface UnitsData {
  programs: Program[];
  projects: Project[];
}

export function findUnit(data: UnitsData | undefined, unitId: string | null | undefined): Unit | undefined {
  if (!data || !unitId) return undefined;
  return data.programs.find((u) => u.id === unitId) ?? data.projects.find((u) => u.id === unitId);
}

export function programOf(unit: Unit): Project['program'] {
  return 'program' in unit ? unit.program : null;
}

/** Alle programmer og projekter, kalderen har adgang til (F4-05: medlemsbaseret). */
export function useUnits(tenantId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.units(tenantId ?? ''),
    enabled: Boolean(tenantId),
    queryFn: async (): Promise<UnitsData> => {
      const header = { 'X-Tenant-ID': tenantId ?? '' };
      const [programs, projects] = await Promise.all([
        fetchAllPages(async (cursor) =>
          required((await api.GET('/programs', { params: { header, query: { limit: PAGE_LIMIT, cursor } } })).data),
        ),
        fetchAllPages(async (cursor) =>
          required((await api.GET('/projects', { params: { header, query: { limit: PAGE_LIMIT, cursor } } })).data),
        ),
      ]);
      return { programs, projects };
    },
  });
}

export type CreateUnitInput =
  | { unitType: 'PROGRAM'; body: ProgramCreate; idempotencyKey: string }
  | { unitType: 'PROJECT'; body: ProjectCreate; idempotencyKey: string };

export function useCreateUnit(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: CreateUnitInput): Promise<Unit> => {
      const header = { 'X-Tenant-ID': tenantId, 'Idempotency-Key': input.idempotencyKey };
      if (input.unitType === 'PROGRAM') {
        return required((await api.POST('/programs', { params: { header }, body: input.body })).data);
      }
      return required((await api.POST('/projects', { params: { header }, body: input.body })).data);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.units(tenantId) }),
  });
}

export type UpdateUnitInput =
  | { unitType: 'PROGRAM'; id: string; version: number; body: ProgramUpdate }
  | { unitType: 'PROJECT'; id: string; version: number; body: ProjectUpdate };

export function useUpdateUnit(tenantId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: UpdateUnitInput): Promise<Unit> => {
      const header = { 'X-Tenant-ID': tenantId, 'If-Match': ifMatch(input.version) };
      if (input.unitType === 'PROGRAM') {
        return required(
          (await api.PATCH('/programs/{programId}', { params: { header, path: { programId: input.id } }, body: input.body }))
            .data,
        );
      }
      return required(
        (await api.PATCH('/projects/{projectId}', { params: { header, path: { projectId: input.id } }, body: input.body }))
          .data,
      );
    },
    // Også ved 412 genindlæses listen, så »Genindlæs seneste version« viser nyeste data (05 §6.5).
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.units(tenantId) }),
  });
}
