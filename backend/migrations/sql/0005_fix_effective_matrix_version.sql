-- Risk Management MVP – CR-2026-12-12-fase5-catalogs-matrix (F5-13)
-- Frosset kopi af effective_matrix_version_id() fra docs/02-database-schema.sql
-- (SHA-256 254a232e73a86bf8e09965f32bc96aecfc9efb9db054987852d85d0c9ed99888).
-- Lokal matrixkonfiguration prioriteres nu før tenantstandarden (NULL-sortering ved DESC).

BEGIN;

CREATE OR REPLACE FUNCTION risk_management.effective_matrix_version_id(p_tenant uuid, p_unit uuid)
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
    SELECT mv.id
    FROM matrix_configurations mc
    JOIN matrix_versions mv
      ON mv.tenant_id = mc.tenant_id
     AND mv.configuration_id = mc.id
     AND mv.status = 'published'
    WHERE mc.tenant_id = p_tenant
      AND mc.is_active
      AND (mc.unit_id = p_unit OR mc.unit_id IS NULL)
    -- CR-2026-12-12-fase5-catalogs-matrix (F5-13): (mc.unit_id = p_unit) er NULL for
    -- tenantkonfigurationen og sorteres først ved DESC; den lokale konfiguration vinder nu.
    ORDER BY (mc.unit_id IS NOT NULL) DESC, mv.version_no DESC
    LIMIT 1
$$;

COMMIT;
