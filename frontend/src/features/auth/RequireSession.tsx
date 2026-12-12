import { useTranslation } from 'react-i18next';
import { Navigate, Outlet } from 'react-router';
import { ApiProblemError } from '../../api/problem';
import { ErrorState } from '../../components/ErrorState';
import { LoadingSkeleton } from '../../components/LoadingSkeleton';
import { useSession } from '../../contexts/session';
import { NoProfileState } from './NoProfileState';

export const NO_ACTIVE_PROFILE = 'NO_ACTIVE_PROFILE';

/** Kræver login og en indlæst `getMe` (tenantless) før tenant-scopede sider. */
export function RequireSession() {
  const { t } = useTranslation();
  const { isAuthenticated, me, meLoading, meError, refetchMe } = useSession();

  if (!isAuthenticated) return <Navigate to="/login" replace />;
  if (meError instanceof ApiProblemError) {
    if (meError.kind === 'unauthorized') return <Navigate to="/login" replace />;
    if (meError.kind === 'forbidden' && meError.problem?.code === NO_ACTIVE_PROFILE) {
      return <NoProfileState />;
    }
    return <ErrorState message={t(`problem.${meError.kind}`)} traceId={meError.traceId} onRetry={refetchMe} />;
  }
  if (meError) return <ErrorState onRetry={refetchMe} />;
  if (meLoading || !me) return <LoadingSkeleton />;
  return <Outlet />;
}

/** Kræver en valgt tenant blandt brugerens profiler (UX-002). */
export function RequireTenant() {
  const { activeTenant } = useSession();
  if (!activeTenant) return <Navigate to="/select-tenant" replace />;
  return <Outlet />;
}
