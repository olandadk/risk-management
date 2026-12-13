/**
 * Rapporter via den typed klient (04 `createRiskReport`; UX-015, flow 8.8). Filen returneres
 * direkte i HTTP-svaret – ingen polling, jobstatus eller gemt rapport (SYNC-001, 05 §13.4).
 */
import { useMutation } from '@tanstack/react-query';
import { required } from '../../api/forms';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/services';
import type { UnitType } from '../units/api';

export type ReportRequest = components['schemas']['ReportRequest'];
export type ReportFormat = ReportRequest['format'];
export type Language = components['schemas']['Language'];

export const REPORT_FORMATS: readonly ReportFormat[] = ['PDF', 'PPTX'];

export interface GeneratedReport {
  blob: Blob;
  fileName: string;
}

/** Filnavn fra `Content-Disposition` (RFC 6266): `filename*` (UTF-8) før `filename`. */
export function fileNameFrom(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const extended = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (extended?.[1]) {
    try {
      return decodeURIComponent(extended[1]);
    } catch {
      // ugyldig kodning – brug ASCII-navnet
    }
  }
  const plain = /filename="([^"]+)"/i.exec(header);
  return plain?.[1] ?? fallback;
}

export function useGenerateReport(tenantId: string, unit: { unitType: UnitType; unitId: string }) {
  const { api } = useServices();
  return useMutation({
    mutationFn: async ({ body, idempotencyKey }: { body: ReportRequest; idempotencyKey: string }): Promise<GeneratedReport> => {
      const { data, response } = await api.POST('/units/{unitType}/{unitId}/reports', {
        params: {
          header: { 'X-Tenant-ID': tenantId, 'Idempotency-Key': idempotencyKey },
          path: { unitType: unit.unitType, unitId: unit.unitId },
        },
        body,
        parseAs: 'blob',
      });
      const fallback = `report.${body.format === 'PDF' ? 'pdf' : 'pptx'}`;
      return {
        blob: required(data as Blob | undefined),
        fileName: fileNameFrom(response.headers.get('Content-Disposition'), fallback),
      };
    },
  });
}

/** Start download af en Blob i browseren (flow 8.8 trin 6). */
export function downloadBlob(blob: Blob, fileName: string): void {
  if (typeof URL.createObjectURL !== 'function') return;
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Tekstfarve på en brugervalgt primærfarve (F10-11; samme regel som backend): lys tekst, hvis den
 * giver bedst WCAG-kontrast, ellers mørk. Luminanserne for tokenfarverne er konstanter, så der ikke
 * står farveliteraler uden for tokens.css.
 */
const LIGHT_TEXT_LUMINANCE = 1; // --color-on-primary
const DARK_TEXT_LUMINANCE = 0.0227; // --color-text

function channel(value: number): number {
  const c = value / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

export function luminance(hex: string): number {
  const digits = hex.replace(/^#/, '');
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(digits.slice(i, i + 2), 16));
  return 0.2126 * channel(r ?? 0) + 0.7152 * channel(g ?? 0) + 0.0722 * channel(b ?? 0);
}

function ratio(a: number, b: number): number {
  const [hi, lo] = a > b ? [a, b] : [b, a];
  return (hi + 0.05) / (lo + 0.05);
}

export function prefersLightText(hex: string): boolean {
  const l = luminance(hex);
  return ratio(l, LIGHT_TEXT_LUMINANCE) >= ratio(l, DARK_TEXT_LUMINANCE);
}

export const PRIMARY_COLOR_PATTERN = /^#[0-9A-Fa-f]{6}$/;
