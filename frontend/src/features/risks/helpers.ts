import { useTranslation } from 'react-i18next';
import type { RiskDetail, RiskUpdate } from './api';

/** Formularværdier for kernefelterne (UX-008 overbliksformular). Tom streng = ikke angivet. */
export interface RiskFormValues {
  title: string;
  riskEvent: string;
  cause: string;
  consequence: string;
  objectiveId: string;
  categoryId: string;
  ownerUserId: string;
  nextReviewDate: string;
}

export const EMPTY_FORM: RiskFormValues = {
  title: '',
  riskEvent: '',
  cause: '',
  consequence: '',
  objectiveId: '',
  categoryId: '',
  ownerUserId: '',
  nextReviewDate: '',
};

export function formFromRisk(risk: RiskDetail): RiskFormValues {
  return {
    title: risk.title,
    riskEvent: risk.riskEvent,
    cause: risk.cause ?? '',
    consequence: risk.consequence ?? '',
    objectiveId: risk.objective?.id ?? '',
    categoryId: risk.category?.id ?? '',
    ownerUserId: risk.owner?.id ?? '',
    nextReviewDate: risk.nextReviewDate ?? '',
  };
}

const NULLABLE = ['cause', 'consequence', 'objectiveId', 'categoryId', 'ownerUserId', 'nextReviewDate'] as const;

/**
 * Kun ændrede felter sendes (PATCH-semantik). Uændrede referencer sendes ikke igen, så fx en
 * senere deaktiveret ansvarlig ikke blokerer en titelrettelse (F6-07).
 */
export function diffForUpdate(before: RiskFormValues, after: RiskFormValues): RiskUpdate {
  const body: RiskUpdate = {};
  if (after.title.trim() !== before.title.trim()) body.title = after.title.trim();
  if (after.riskEvent.trim() !== before.riskEvent.trim()) body.riskEvent = after.riskEvent.trim();
  for (const key of NULLABLE) {
    const next = after[key].trim();
    if (next !== before[key].trim()) body[key] = next || null;
  }
  return body;
}

export type ChecklistItem = 'objective' | 'riskEvent' | 'cause' | 'consequence' | 'category' | 'inherent' | 'residual';

/**
 * Klientens aktiveringscheckliste (UX-008 Aktiveringspanel, RSK-010). Kun en hjælp – API'et
 * validerer altid igen (activateRisk 422).
 */
export function activationChecklist(risk: RiskDetail): { item: ChecklistItem; done: boolean }[] {
  return [
    { item: 'objective', done: Boolean(risk.objective) },
    { item: 'riskEvent', done: Boolean(risk.riskEvent.trim()) },
    { item: 'cause', done: Boolean(risk.cause?.trim()) },
    { item: 'consequence', done: Boolean(risk.consequence?.trim()) },
    { item: 'category', done: Boolean(risk.category) },
    { item: 'inherent', done: Boolean(risk.inherent) },
    { item: 'residual', done: Boolean(risk.residual) },
  ];
}

/** Felter, der skal være udfyldt for aktive risici (RSK-010); må ikke nulstilles (F6-07). */
export const REQUIRED_WHEN_ACTIVE: readonly (keyof RiskFormValues)[] = [
  'title',
  'riskEvent',
  'cause',
  'consequence',
  'objectiveId',
  'categoryId',
];

export function validateForm(values: RiskFormValues, active: boolean): Partial<Record<keyof RiskFormValues, 'required'>> {
  const errors: Partial<Record<keyof RiskFormValues, 'required'>> = {};
  const required = active ? REQUIRED_WHEN_ACTIVE : (['title', 'riskEvent'] as const);
  for (const key of required) if (!values[key].trim()) errors[key] = 'required';
  return errors;
}

/** Dato/tid på brugerens UI-sprog (05 §10). */
export function useFormatDate() {
  const { i18n } = useTranslation();
  return (value: string | null | undefined, withTime = false) => {
    if (!value) return '–';
    const date = new Date(value.length === 10 ? `${value}T00:00:00` : value);
    return withTime
      ? date.toLocaleString(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })
      : date.toLocaleDateString(i18n.language, { dateStyle: 'medium' });
  };
}
