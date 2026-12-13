-- Risk Management MVP – CR-2026-12-12-fase6-risks (F6-10)
-- Frosset kopi af v_effective_matrix_versions fra docs/02-database-schema.sql
-- (SHA-256 3a6806bda06da689896f6a66f6a1bc0cb217472604dc7119378bfa75646280a6).
-- Lokal matrixkonfiguration prioriteres før tenantstandarden (samme NULL-sortering som F5-13).
-- Kolonnenavne og -typer er uændrede, så afhængige views (v_current_risk_assessment_values)
-- består. security_invoker sættes eksplicit igen, så RLS fortsat gælder gennem viewet.

BEGIN;

CREATE OR REPLACE VIEW risk_management.v_effective_matrix_versions AS
SELECT
    u.tenant_id,
    u.id AS unit_id,
    effective.matrix_version_id,
    effective.configuration_id,
    effective.is_local
FROM organizational_units u
CROSS JOIN LATERAL (
    SELECT
        mv.id AS matrix_version_id,
        mc.id AS configuration_id,
        (mc.unit_id IS NOT NULL) AS is_local
    FROM matrix_configurations mc
    JOIN matrix_versions mv
      ON mv.tenant_id = mc.tenant_id
     AND mv.configuration_id = mc.id
     AND mv.status = 'published'
    WHERE mc.tenant_id = u.tenant_id
      AND mc.is_active
      AND (mc.unit_id = u.id OR mc.unit_id IS NULL)
    -- CR-2026-12-12-fase6-risks (F6-10): samme NULL-sortering som F5-13; den lokale
    -- konfiguration vinder nu over tenantstandarden, og is_local er aldrig NULL.
    ORDER BY (mc.unit_id IS NOT NULL) DESC, mv.version_no DESC
    LIMIT 1
) effective;

ALTER VIEW risk_management.v_effective_matrix_versions SET (security_invoker = true);

COMMIT;
