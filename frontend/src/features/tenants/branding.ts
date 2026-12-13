/** Klientvalidering for UX-023 (04 `Branding`); serveren er autoritativ (05 §10). */
import { PRIMARY_COLOR_PATTERN } from '../reports/api';

function isHttpsUrl(value: string): boolean {
  try {
    return new URL(value).protocol === 'https:';
  } catch {
    return false;
  }
}

export function validateBranding(logoUrl: string, primaryColor: string) {
  const errors: { logoUrl?: string; primaryColor?: string } = {};
  const url = logoUrl.trim();
  if (url && !isHttpsUrl(url)) errors.logoUrl = 'branding.errors.logoUrl';
  if (primaryColor.trim() && !PRIMARY_COLOR_PATTERN.test(primaryColor.trim())) {
    errors.primaryColor = 'branding.errors.primaryColor';
  }
  return errors;
}
