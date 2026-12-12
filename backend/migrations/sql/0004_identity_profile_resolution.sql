-- Risk Management MVP – CR-2026-12-12-fase3-identity (F3-01/F3-02)
-- Frosset kopi af identitetsblokken fra docs/02-database-schema.sql og den tilhørende
-- grantblok fra docs/02b-database-roles.sql. Returtypen for resolve_identity_tenants ændres,
-- så funktionen droppes og genoprettes; dens ejerskab og EXECUTE-grants fra 02b gen-anvendes.

BEGIN;

DROP FUNCTION risk_management.resolve_identity_tenants(uuid, uuid);

CREATE FUNCTION resolve_identity_tenants(p_entra_tid uuid, p_entra_oid uuid)
RETURNS TABLE(tenant_id uuid, user_id uuid, tenant_name text, is_company_admin boolean,
              display_name text, email text, preferred_language preferred_language)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = risk_management, pg_temp AS $$
 -- CR-2026-12-12-fase3-identity (F3-01): also returns the caller's own profile fields
 -- (display_name, email, preferred_language) per tenant profile. No risk data.
 SELECT u.tenant_id, u.id, t.name,
        EXISTS(SELECT 1 FROM tenant_user_roles r
               WHERE r.tenant_id = u.tenant_id AND r.user_id = u.id
                 AND r.role = 'tenant_admin'),
        u.display_name, u.email, u.preferred_language
 FROM users u JOIN tenants t ON t.id = u.tenant_id
 WHERE u.entra_tenant_id = p_entra_tid AND u.entra_object_id = p_entra_oid
   AND u.status = 'active' AND t.status = 'active';
$$;
REVOKE ALL ON FUNCTION resolve_identity_tenants(uuid,uuid) FROM PUBLIC;

-- CR-2026-12-12-fase3-identity (F3-02): tenantless language preference sync.
-- Sets preferred_language on every active profile of the verified Entra identity in
-- active tenants. Same ownership/EXECUTE model as resolve_identity_tenants (see 02b):
-- owner risk_identity_definer (BYPASSRLS, column UPDATE on users.preferred_language only),
-- EXECUTE only for risk_identity_resolver. Returns the number of changed profiles.
CREATE FUNCTION update_identity_preferred_language(p_entra_tid uuid, p_entra_oid uuid,
                                                   p_language preferred_language)
RETURNS integer
LANGUAGE sql VOLATILE SECURITY DEFINER
SET search_path = risk_management, pg_temp AS $$
 WITH changed AS (
   UPDATE users u SET preferred_language = p_language
   FROM tenants t
   WHERE t.id = u.tenant_id
     AND u.entra_tenant_id = p_entra_tid AND u.entra_object_id = p_entra_oid
     AND u.status = 'active' AND t.status = 'active'
     AND u.preferred_language IS DISTINCT FROM p_language
   RETURNING 1
 )
 SELECT count(*)::integer FROM changed;
$$;
REVOKE ALL ON FUNCTION update_identity_preferred_language(uuid,uuid,preferred_language) FROM PUBLIC;

-- Gen-anvend 02b for resolve_identity_tenants (DROP FUNCTION fjernede ejerskab og grants).
ALTER FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    OWNER TO risk_identity_definer;
GRANT EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    TO risk_identity_resolver;
REVOKE EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    FROM risk_app, PUBLIC;

-- CR-2026-12-12-fase3-identity (F3-02): tenantless language preference sync.
GRANT UPDATE (preferred_language) ON risk_management.users TO risk_identity_definer;
ALTER FUNCTION risk_management.update_identity_preferred_language(uuid, uuid, risk_management.preferred_language)
    OWNER TO risk_identity_definer;
GRANT EXECUTE ON FUNCTION risk_management.update_identity_preferred_language(uuid, uuid, risk_management.preferred_language)
    TO risk_identity_resolver;
REVOKE EXECUTE ON FUNCTION risk_management.update_identity_preferred_language(uuid, uuid, risk_management.preferred_language)
    FROM risk_app, PUBLIC;

COMMIT;
