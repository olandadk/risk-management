import { useSession } from '../../contexts/session';
import { useTenantMembers } from './api';

/**
 * Rettighedsgates for administration (05 §3.2–3.3, UX-A04). Kun UX – API'et er autoritativt.
 *
 * F4-04 (accepteret MVP-adfærd, lukket 2026-12-12): API'et eksponerer ikke brugerens egen rolle i en enhed. Om brugeren er
 * enhedsadministrator, afledes derfor af, om `listTenantMembers` er tilladt (F4-05: kun
 * tenantadmin og brugere med UNIT_ADMIN i mindst én enhed). En enhedsadmin i én enhed kan se
 * administrationskontroller i en anden enhed; API'et afviser da med 403, som vises neutralt.
 */
export function useAdminCapabilities() {
  const { activeTenant } = useSession();
  const isTenantAdmin = activeTenant?.tenantRole === 'TENANT_ADMIN';
  const probe = useTenantMembers(activeTenant?.id, { enabled: Boolean(activeTenant) && !isTenantAdmin });
  return {
    isTenantAdmin,
    mayAdministerUnitMembers: isTenantAdmin || probe.isSuccess,
  };
}
