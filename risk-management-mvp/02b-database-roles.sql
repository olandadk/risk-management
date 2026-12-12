-- Risk Management MVP - PostgreSQL Role Bootstrap (REV-007)
-- Run once per database cluster/instance before starting FastAPI.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_identity_definer') THEN
        CREATE ROLE risk_identity_definer NOLOGIN BYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_identity_resolver') THEN
        CREATE ROLE risk_identity_resolver NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_app') THEN
        CREATE ROLE risk_app NOLOGIN;
    END IF;
END $$;

-- Minimal privileges for identity definer (used solely to own resolve_identity_tenants)
GRANT USAGE ON SCHEMA risk_management TO risk_identity_definer;
GRANT SELECT ON risk_management.users,
                risk_management.tenants,
                risk_management.tenant_user_roles
    TO risk_identity_definer;

ALTER FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    OWNER TO risk_identity_definer;

-- Resolver role: may ONLY execute resolve_identity_tenants
REVOKE ALL ON ALL TABLES IN SCHEMA risk_management FROM risk_identity_resolver;
GRANT USAGE ON SCHEMA risk_management TO risk_identity_resolver;
GRANT EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    TO risk_identity_resolver;

-- Standard tenant-scoped runtime role
GRANT USAGE ON SCHEMA risk_management TO risk_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA risk_management TO risk_app;
GRANT SELECT ON risk_management.product_template_versions,
                risk_management.product_template_level_labels,
                risk_management.product_template_matrix_cells,
                risk_management.product_template_catalog_items
    TO risk_app;
REVOKE INSERT, UPDATE, DELETE ON risk_management.product_template_versions,
                                  risk_management.product_template_level_labels,
                                  risk_management.product_template_matrix_cells,
                                  risk_management.product_template_catalog_items
    FROM risk_app;
REVOKE UPDATE, DELETE ON risk_management.audit_events,
                          risk_management.risk_assessments,
                          risk_management.risk_assessment_values,
                          risk_management.risk_status_history,
                          risk_management.risk_ownership_history,
                          risk_management.mitigating_action_history,
                          risk_management.follow_up_entries,
                          risk_management.user_anonymization_events
    FROM risk_app;
REVOKE EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    FROM risk_app, PUBLIC;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA risk_management TO risk_app;

COMMIT;