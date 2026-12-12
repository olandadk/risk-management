import { useTranslation } from 'react-i18next';
import { EmptyState } from '../components/EmptyState';
import { PageHeader } from '../components/PageHeader';

/** Startside uden kontekst. Erstattes af login/tenantvalg (UX-001/UX-002) i Fase 3. */
export function StartPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t('start.title')} />
      <EmptyState title={t('start.noContext.title')} body={t('start.noContext.body')} />
    </>
  );
}
