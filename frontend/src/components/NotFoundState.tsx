import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

/**
 * Neutral 404 (05 §6.2, UX-A03). Skelner bevidst ikke mellem »findes ikke« og »ingen adgang«.
 * Linket peger på forsiden, indtil registeret findes (Fase 6/8).
 */
export function NotFoundState() {
  const { t } = useTranslation();
  return (
    <section className="state-panel" aria-labelledby="not-found-title">
      <h2 id="not-found-title">{t('state.notFound.title')}</h2>
      <p>{t('state.notFound.body')}</p>
      <Link to="/">{t('state.notFound.back')}</Link>
    </section>
  );
}
