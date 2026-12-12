import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../contexts/session';
import { SUPPORTED_LANGUAGES, type Language } from '../i18n';

/**
 * Sprogskifter DA/EN (05 §4.1). Skifter systemtekst (UX-A39) og gemmes i brugerprofilen via
 * `updateMyPreferences`, når brugeren er logget ind (I18N-003; synkroniseres på tværs af
 * brugerens tenantprofiler, CR-2026-12-12-fase3-identity F3-02).
 */
export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const { setLanguage, languagePending } = useSession();
  const [saveFailed, setSaveFailed] = useState(false);
  const current = i18n.resolvedLanguage as Language | undefined;

  async function choose(language: Language) {
    setSaveFailed(false);
    try {
      await setLanguage(language);
    } catch {
      setSaveFailed(true);
    }
  }

  return (
    <fieldset className="language-switcher" disabled={languagePending}>
      <legend className="visually-hidden">{t('shell.language.label')}</legend>
      {SUPPORTED_LANGUAGES.map((language) => (
        <button
          key={language}
          type="button"
          className="button"
          lang={language}
          aria-pressed={current === language}
          aria-label={t(`shell.language.${language}`)}
          onClick={() => void choose(language)}
        >
          {language.toUpperCase()}
        </button>
      ))}
      {saveFailed ? (
        <span role="alert" className="form-error">
          {t('shell.language.saveFailed')}
        </span>
      ) : null}
    </fieldset>
  );
}
