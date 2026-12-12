/**
 * Systemtekst på dansk og engelsk i separate ressourcer (I18N-001, I18N-006).
 * Brugerindtastet indhold oversættes aldrig (I18N-005). Nye sprog tilføjes som ny ressource
 * og ny værdi i `Language` i 04-api-spec.yaml (I18N-007).
 */
import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import type { components } from '../api/generated/schema';
import da from './da/common.json';
import en from './en/common.json';

export type Language = components['schemas']['Language'];

export const SUPPORTED_LANGUAGES: readonly Language[] = ['da', 'en'];
export const FALLBACK_LANGUAGE: Language = 'da';

export const resources = {
  da: { common: da },
  en: { common: en },
} as const;

/**
 * Sprog før brugerens profilsprog kendes (F1-03): engelsk browser → `en`, ellers `da`.
 * Fra Fase 3 overtager `MeContext.preferredLanguage`.
 */
export function detectInitialLanguage(browserLanguages: readonly string[]): Language {
  const first = browserLanguages[0]?.toLowerCase() ?? '';
  return first.startsWith('en') ? 'en' : FALLBACK_LANGUAGE;
}

function applyDocumentLanguage(language: string): void {
  if (typeof document !== 'undefined') document.documentElement.lang = language;
}

export async function initI18n(language: Language): Promise<typeof i18n> {
  if (!i18n.isInitialized) {
    i18n.on('languageChanged', applyDocumentLanguage);
    await i18n.use(initReactI18next).init({
      resources,
      lng: language,
      fallbackLng: FALLBACK_LANGUAGE,
      supportedLngs: [...SUPPORTED_LANGUAGES],
      defaultNS: 'common',
      ns: ['common'],
      interpolation: { escapeValue: false },
      returnNull: false,
    });
  } else {
    await i18n.changeLanguage(language);
  }
  applyDocumentLanguage(language);
  return i18n;
}

export default i18n;
