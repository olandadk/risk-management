import type { Assessment, AssessmentDraft, PartialRating } from './api';

export type RatingKind = 'inherent' | 'residual' | 'target';
export const RATING_KINDS: readonly RatingKind[] = ['inherent', 'residual', 'target'];

/** Formularværdi for én vurderingstype; null = ikke valgt endnu. */
export interface RatingDraft {
  probability: number | null;
  impact: number | null;
  rationale: string;
}

export type Values = Record<RatingKind, RatingDraft>;
export type Errors = Partial<Record<RatingKind, Partial<Record<keyof RatingDraft, string>>>>;

export function fromRating(r: PartialRating | null | undefined): RatingDraft {
  return { probability: r?.probability ?? null, impact: r?.impact ?? null, rationale: r?.rationale ?? '' };
}

export function initialValues(draft: AssessmentDraft | null, current: Assessment | null): { values: Values; target: boolean } {
  // Serverkladde har forrang; ellers seneste gemte værdier som arbejdsudkast (UX-009 Ny vurdering).
  const source = draft ?? current;
  return {
    values: {
      inherent: fromRating(source?.inherent),
      residual: fromRating(source?.residual),
      target: fromRating(source?.target),
    },
    target: Boolean(source?.target),
  };
}

export function toPartial(r: RatingDraft): PartialRating | null {
  const result: PartialRating = {};
  if (r.probability !== null) result.probability = r.probability;
  if (r.impact !== null) result.impact = r.impact;
  if (r.rationale.trim()) result.rationale = r.rationale.trim();
  return Object.keys(result).length > 0 ? result : null;
}

/** Ny vurdering kræver P, I og begrundelse for hver aktiv type (UX-009, ASM-003). */
export function validateRatings(values: Values, withTarget: boolean, requiredText: string): Errors {
  const errors: Errors = {};
  for (const kind of RATING_KINDS) {
    if (kind === 'target' && !withTarget) continue;
    const r = values[kind];
    const e: Partial<Record<keyof RatingDraft, string>> = {};
    if (r.probability === null) e.probability = requiredText;
    if (r.impact === null) e.impact = requiredText;
    if (!r.rationale.trim()) e.rationale = requiredText;
    if (Object.keys(e).length > 0) errors[kind] = e;
  }
  return errors;
}
