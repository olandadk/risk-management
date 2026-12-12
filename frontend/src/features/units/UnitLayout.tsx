import { useEffect } from 'react';
import { Outlet, useParams } from 'react-router';
import { NotFoundState } from '../../components/NotFoundState';
import { QueryState } from '../../components/QueryState';
import { useSession } from '../../contexts/session';
import { findUnit, useUnits, type Unit } from './api';

export interface UnitOutletContext {
  unit: Unit;
}

/**
 * Enhedskontekst for `/u/:unitId/…` (05 §4.4). Kun enheder, API'et returnerer for kalderen,
 * accepteres; ukendte/utilgængelige ID'er giver neutral 404 uden metadata (UX-A03, 05 §3.2).
 */
export function UnitLayout() {
  const { unitId } = useParams();
  const { activeTenant, setActiveUnit } = useSession();
  const units = useUnits(activeTenant?.id);
  const unit = findUnit(units.data, unitId);

  useEffect(() => {
    if (unit) setActiveUnit(unit.id);
  }, [unit, setActiveUnit]);

  if (units.isPending || units.error) return <QueryState query={units} />;
  if (!unit) return <NotFoundState />;
  return <Outlet context={{ unit } satisfies UnitOutletContext} />;
}
