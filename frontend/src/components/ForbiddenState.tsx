import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

/** Neutral adgangsfejl uden oplysninger om den skjulte ressource (05 §6.2, UX-A03). */
export function ForbiddenState() {
  const { t } = useTranslation();
  return (
    <section className="state-panel" aria-labelledby="forbidden-title">
      <h2 id="forbidden-title">{t('state.forbidden.title')}</h2>
      <p>{t('state.forbidden.body')}</p>
      <Link to="/">{t('state.forbidden.back')}</Link>
    </section>
  );
}
