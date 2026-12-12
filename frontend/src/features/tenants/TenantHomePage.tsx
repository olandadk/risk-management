import { useTranslation } from 'react-i18next';
import { ApiProblemError } from '../../api/problem';
import { EmptyState } from '../../components/EmptyState';
import { ErrorState } from '../../components/ErrorState';
import { LoadingSkeleton } from '../../components/LoadingSkeleton';
import { NotFoundState } from '../../components/NotFoundState';
import { PageHeader } from '../../components/PageHeader';
import { useSession } from '../../contexts/session';
import { useTenantConfig } from './useTenantConfig';

/**
 * Startside for den valgte tenant. Enhedsvalg (UX-003) bygges i Fase 4; indtil da vises en
 * tom tilstand uden fiktive data.
 */
export function TenantHomePage() {
  const { t } = useTranslation();
  const { activeTenant } = useSession();
  const tenant = useTenantConfig(activeTenant?.id);

  if (tenant.isPending) return <LoadingSkeleton />;
  if (tenant.error instanceof ApiProblemError && tenant.error.kind === 'notFound') return <NotFoundState />;
  if (tenant.error || !tenant.data) {
    const error = tenant.error instanceof ApiProblemError ? tenant.error : null;
    return (
      <ErrorState
        message={error ? t(`problem.${error.kind}`) : undefined}
        traceId={error?.traceId}
        onRetry={() => void tenant.refetch()}
      />
    );
  }
  return (
    <>
      <PageHeader title={tenant.data.name} />
      <EmptyState title={t('tenant.home.noUnit.title')} body={t('tenant.home.noUnit.body')} />
    </>
  );
}
