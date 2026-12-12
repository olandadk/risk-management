import { useTranslation } from 'react-i18next';
import { SUPPORTED_LANGUAGES, type Language } from '../i18n';

/**
 * Sprogskifter DA/EN (05 §4.1). Skifter kun systemtekst (UX-A39).
 * Gemning i brugerprofilen (I18N-003, updateMyPreferences) kommer i Fase 3.
 */
export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const current = i18n.resolvedLanguage as Language | undefined;
  return (
    <fieldset className="language-switcher">
      <legend className="visually-hidden">{t('shell.language.label')}</legend>
      {SUPPORTED_LANGUAGES.map((language) => (
        <button
          key={language}
          type="button"
          className="button"
          lang={language}
          aria-pressed={current === language}
          aria-label={t(`shell.language.${language}`)}
          onClick={() => void i18n.changeLanguage(language)}
        >
          {language.toUpperCase()}
        </button>
      ))}
    </fieldset>
  );
}
