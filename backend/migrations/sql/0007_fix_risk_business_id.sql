-- Risk Management MVP – CR-2026-12-13-fase12-security-release (F12-11)
-- Frosset kopi af assign_risk_business_id() fra docs/02-database-schema.sql.
-- Risk ID afkortes ikke længere ved enhedens risiko nr. 1000+ (lpad med GREATEST(3, length)).

BEGIN;

CREATE OR REPLACE FUNCTION risk_management.assign_risk_business_id()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    unit_code text;
    allocated bigint;
BEGIN
    IF NEW.business_id IS NOT NULL AND btrim(NEW.business_id) <> '' THEN
        RETURN NEW;
    END IF;

    SELECT code INTO unit_code
    FROM organizational_units
    WHERE tenant_id = NEW.tenant_id AND id = NEW.origin_unit_id;

    IF unit_code IS NULL THEN
        RAISE EXCEPTION 'origin_unit_id does not reference a valid unit';
    END IF;

    INSERT INTO unit_risk_counters (tenant_id, unit_id, next_number)
    VALUES (NEW.tenant_id, NEW.origin_unit_id, 2)
    ON CONFLICT (tenant_id, unit_id)
    DO UPDATE SET next_number = unit_risk_counters.next_number + 1
    RETURNING next_number - 1 INTO allocated;

    -- CR-2026-12-13-fase12-security-release (F12-11): lpad afkorter længere strenge, så nr. 1000
    -- blev til '100'. Mindst 3 cifre (001–999 uændret); 1000+ bevares uafkortet.
    NEW.business_id := unit_code || '-' || lpad(allocated::text, GREATEST(3, length(allocated::text)), '0');
    RETURN NEW;
END;
$$;

COMMIT;
