-- Risk Management MVP – CR-2026-12-12-fase2-matrix-trigger (F2-05, Løsning A)
-- Frosset kopi af prevent_published_matrix_component_change() fra docs/02-database-schema.sql
-- (SHA-256 c4c5f8c3565fccb5d334e8da9613e659e7155b06c38344d09ce70963b97ee997).
-- Variablen row_version er omdøbt til v_row_version; kolonner kvalificeres (alias mv).

BEGIN;

CREATE OR REPLACE FUNCTION risk_management.prevent_published_matrix_component_change()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    row_tenant uuid;
    v_row_version uuid;
    version_status matrix_version_status;
BEGIN
    IF TG_OP = 'DELETE' THEN
        row_tenant := OLD.tenant_id;
        v_row_version := OLD.matrix_version_id;
    ELSE
        row_tenant := NEW.tenant_id;
        v_row_version := NEW.matrix_version_id;
    END IF;

    -- CR-2026-12-12-fase2-matrix-trigger (F2-05): variablen hed tidligere row_version og var
    -- tvetydig med kolonnen matrix_versions.row_version. Kolonner kvalificeres eksplicit.
    SELECT mv.status INTO version_status
    FROM matrix_versions mv
    WHERE mv.tenant_id = row_tenant AND mv.id = v_row_version;

    IF version_status = 'published' THEN
        RAISE EXCEPTION 'Components of a published matrix version are immutable';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

COMMIT;
