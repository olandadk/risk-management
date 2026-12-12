import { useSession } from '../../contexts/session';
import { findUnit, useUnits } from './api';

/** Den aktive enhed, hvis den stadig er blandt kalderens tilgængelige enheder (UX-A01). */
export function useActiveUnit() {
  const { activeTenant, activeUnitId } = useSession();
  const units = useUnits(activeTenant?.id);
  return { unit: findUnit(units.data, activeUnitId), units };
}
