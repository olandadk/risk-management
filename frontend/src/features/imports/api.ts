/**
 * Excel-import via den typed klient (04 tag Imports; UX-014, flow 8.7). Preview og bekræftelse
 * er synkrone HTTP-kald – ingen polling eller jobstatus (SYNC-001, 05 §13.4).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import { queryKeys } from '../../contexts/session';
import type { UnitType } from '../units/api';

export type ImportPreview = components['schemas']['ImportPreview'];
export type ImportIssue = components['schemas']['ImportIssue'];
export type ImportPreviewRow = components['schemas']['ImportPreviewRow'];
export type ImportConfirm = components['schemas']['ImportConfirm'];
export type ImportResult = components['schemas']['ImportResult'];
export type CatalogResolution = components['schemas']['CatalogResolution'];
export type Language = components['schemas']['Language'];

/** 05 UX-014 trin 1: kun `.xlsx` vælges i browseren; serveren validerer altid selv. */
export const XLSX_EXTENSION = '.xlsx';
export const XLSX_MEDIA_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

/**
 * Klientforhåndstjek af størrelse efter API-grænsen (05 §10 »Import«; F9-06: 5 MB, konfigurerbar
 * i backend). Serveren er autoritativ og svarer 413, hvis grænsen er sat lavere.
 */
export const MAX_IMPORT_BYTES = 5 * 1024 * 1024;

export function isXlsx(file: File): boolean {
  return file.name.toLowerCase().endsWith(XLSX_EXTENSION);
}

/** Filstørrelse til visning efter valg (05 UX-014 trin 1). */
export function formatBytes(bytes: number, locale: string): string {
  const format = (value: number, unit: string) =>
    `${new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(value)} ${unit}`;
  if (bytes < 1024) return format(bytes, 'B');
  if (bytes < 1024 * 1024) return format(bytes / 1024, 'KB');
  return format(bytes / (1024 * 1024), 'MB');
}


/** Fordeling af problemer i de tre grupper fra 05 UX-014 trin 2. */
export function groupIssues(issues: readonly ImportIssue[]) {
  return {
    errors: issues.filter((issue) => issue.severity === 'ERROR'),
    warnings: issues.filter(
      (issue) =>
        issue.severity === 'WARNING' &&
        issue.code !== 'UNKNOWN_CATALOG_VALUE' &&
        issue.code !== 'AMBIGUOUS_CATALOG_VALUE',
    ),
  };
}

function header(tenantId: string) {
  return { 'X-Tenant-ID': tenantId };
}

export function useImportPreview(tenantId: string, batchId: string | undefined) {
  const { api } = useServices();
  return useQuery({
    queryKey: queryKeys.importBatch(tenantId, batchId ?? ''),
    enabled: Boolean(tenantId && batchId),
    queryFn: async (): Promise<ImportPreview> =>
      required(
        (
          await api.GET('/imports/batches/{batchId}', {
            params: { header: header(tenantId), path: { batchId: batchId ?? '' } },
          })
        ).data,
      ),
  });
}

/** `downloadImportTemplate`: returnerer filen som Blob til direkte download. */
export function useDownloadTemplate(tenantId: string) {
  const { api } = useServices();
  return useMutation({
    mutationFn: async (language: Language): Promise<Blob> => {
      const { data } = await api.GET('/imports/template', {
        params: { header: header(tenantId), query: { language } },
        parseAs: 'blob',
      });
      return required(data as Blob | undefined);
    },
  });
}

export function usePreviewImport(tenantId: string, unit: { unitType: UnitType; unitId: string }) {
  const { api } = useServices();
  return useMutation({
    mutationFn: async ({ file, idempotencyKey }: { file: File; idempotencyKey: string }): Promise<ImportPreview> => {
      const form = new FormData();
      form.append('file', file, file.name);
      return required(
        (
          await api.POST('/units/{unitType}/{unitId}/imports/preview', {
            params: {
              header: { ...header(tenantId), 'Idempotency-Key': idempotencyKey },
              path: { unitType: unit.unitType, unitId: unit.unitId },
            },
            body: { file: file.name },
            bodySerializer: () => form,
          })
        ).data,
      );
    },
  });
}

export function useConfirmImport(tenantId: string, batchId: string) {
  const { api } = useServices();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: ImportConfirm; idempotencyKey: string }): Promise<ImportResult> =>
      required(
        (
          await api.POST('/imports/batches/{batchId}/confirm', {
            params: { header: { ...header(tenantId), 'Idempotency-Key': idempotencyKey }, path: { batchId } },
            body,
          })
        ).data,
      ),
    // Registeret, detaljer og dashboard deler risikopræfikset; lokale katalogposter kan være oprettet.
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.risksRoot(tenantId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.catalogRoot(tenantId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.importBatch(tenantId, batchId) }),
      ]),
  });
}
