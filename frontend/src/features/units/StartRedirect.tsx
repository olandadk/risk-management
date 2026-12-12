import { Navigate } from 'react-router';
import { QueryState } from '../../components/QueryState';
import { useActiveUnit } from './useActiveUnit';

/**
 * Tenantens startside (UX-001 pkt. 5, flow 8.1 trin 5–6): fortsæt til senest gyldige enhed,
 * ellers til enhedsvalg. Hintet er aldrig autoritativt – kun enheder fra API'et bruges.
 */
export function StartRedirect() {
  const { unit, units } = useActiveUnit();
  if (units.isPending || units.error) return <QueryState query={units} />;
  return <Navigate to={unit ? `/u/${unit.id}/dashboard` : '/select-unit'} replace />;
}
