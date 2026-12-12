import { Outlet } from 'react-router';
import { ForbiddenState } from '../../components/ForbiddenState';
import { useSession } from '../../contexts/session';

/**
 * Tenantadministration (05 §4.3) kun for virksomhedsadministrator (UX-A35/UX-A36).
 * Kun UX: API'et afviser fortsat uautoriserede kald (05 §3.2).
 */
export function RequireTenantAdmin() {
  const { activeTenant } = useSession();
  if (activeTenant?.tenantRole !== 'TENANT_ADMIN') return <ForbiddenState />;
  return <Outlet />;
}
