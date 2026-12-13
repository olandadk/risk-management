-- Risk Management MVP - PostgreSQL schema
-- Version: 2.2 (cross-document contract revision; synchronous import/export)
-- Target: PostgreSQL 15+
-- Contract: 01-requirements.md version 2.0
--
-- This script targets a new database. It creates the risk_management schema,
-- reference data, constraints, indexes, trigger functions and read views.
-- Backend authorization remains mandatory; database constraints are defense-in-depth.

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS risk_management;
SET search_path TO risk_management, public;

-- ---------------------------------------------------------------------------
-- Enumerations
-- ---------------------------------------------------------------------------

CREATE TYPE tenant_status AS ENUM ('active', 'suspended', 'closed');
CREATE TYPE user_status AS ENUM ('active', 'deactivated', 'anonymized');
CREATE TYPE preferred_language AS ENUM ('da', 'en');
CREATE TYPE tenant_role AS ENUM ('tenant_admin', 'member'); -- API: TENANT_ADMIN/MEMBER
CREATE TYPE unit_type AS ENUM ('program', 'project');
CREATE TYPE unit_role AS ENUM ('unit_admin', 'user');
CREATE TYPE risk_status AS ENUM ('draft', 'open', 'mitigating', 'accepted', 'closed');
CREATE TYPE assessment_type AS ENUM ('inherent', 'residual', 'target');
CREATE TYPE matrix_dimension AS ENUM ('probability', 'impact');
CREATE TYPE matrix_version_status AS ENUM ('draft', 'published');
CREATE TYPE risk_zone AS ENUM ('green', 'yellow', 'orange', 'red');
CREATE TYPE action_scope AS ENUM ('common', 'local');
CREATE TYPE action_status AS ENUM ('not_started', 'in_progress', 'completed', 'cancelled');
CREATE TYPE follow_up_type AS ENUM ('observation', 'decision', 'status_update', 'follow_up', 'comment');
CREATE TYPE import_status AS ENUM ('uploaded', 'validated', 'confirmed', 'completed', 'failed', 'cancelled');
CREATE TYPE import_issue_severity AS ENUM ('warning', 'error');
CREATE TYPE import_catalog_type AS ENUM ('risk_objective', 'risk_category');
CREATE TYPE import_catalog_decision AS ENUM ('matched', 'create_local', 'rejected');
CREATE TYPE template_status AS ENUM ('draft', 'published', 'retired');
CREATE TYPE template_catalog_type AS ENUM ('risk_category', 'risk_objective');

-- ---------------------------------------------------------------------------
-- Product-managed standard templates (not tenant data)
-- ---------------------------------------------------------------------------

CREATE TABLE product_template_versions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    version_no          integer NOT NULL CHECK (version_no > 0),
    name                text NOT NULL CHECK (btrim(name) <> ''),
    status              template_status NOT NULL DEFAULT 'draft',
    release_notes       text,
    published_at        timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_product_template_version UNIQUE (version_no),
    CONSTRAINT ck_template_published_at CHECK (
        (status = 'published' AND published_at IS NOT NULL)
        OR status <> 'published'
    )
);

CREATE TABLE product_template_level_labels (
    template_version_id uuid NOT NULL REFERENCES product_template_versions(id) ON DELETE CASCADE,
    dimension           matrix_dimension NOT NULL,
    level               smallint NOT NULL CHECK (level BETWEEN 1 AND 5),
    label_da            text NOT NULL CHECK (btrim(label_da) <> ''),
    label_en            text NOT NULL CHECK (btrim(label_en) <> ''),
    description_da      text,
    description_en      text,
    PRIMARY KEY (template_version_id, dimension, level)
);

CREATE TABLE product_template_matrix_cells (
    template_version_id uuid NOT NULL REFERENCES product_template_versions(id) ON DELETE CASCADE,
    probability         smallint NOT NULL CHECK (probability BETWEEN 1 AND 5),
    impact              smallint NOT NULL CHECK (impact BETWEEN 1 AND 5),
    zone                risk_zone NOT NULL,
    PRIMARY KEY (template_version_id, probability, impact)
);

CREATE TABLE product_template_catalog_items (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    template_version_id uuid NOT NULL REFERENCES product_template_versions(id) ON DELETE CASCADE,
    catalog_type        template_catalog_type NOT NULL,
    code                text NOT NULL CHECK (btrim(code) <> ''),
    name_da             text NOT NULL CHECK (btrim(name_da) <> ''),
    name_en             text NOT NULL CHECK (btrim(name_en) <> ''),
    sort_order          integer NOT NULL DEFAULT 0,
    CONSTRAINT uq_template_catalog_code UNIQUE (template_version_id, catalog_type, code)
);

-- Initial supplier-controlled template. It can be superseded by a new published
-- template version without application code changes.
WITH v AS (
    INSERT INTO product_template_versions (version_no, name, status, release_notes, published_at)
    VALUES (1, 'Risk Management MVP standard', 'published',
            'Initial 5x5 matrix and catalog seed', now())
    RETURNING id
)
INSERT INTO product_template_level_labels
    (template_version_id, dimension, level, label_da, label_en)
SELECT id, dimension, level, label_da, label_en
FROM v
CROSS JOIN (VALUES
    ('probability'::matrix_dimension, 1, 'Sjælden',       'Rare'),
    ('probability'::matrix_dimension, 2, 'Usandsynlig',   'Unlikely'),
    ('probability'::matrix_dimension, 3, 'Mulig',         'Possible'),
    ('probability'::matrix_dimension, 4, 'Sandsynlig',    'Likely'),
    ('probability'::matrix_dimension, 5, 'Næsten sikker', 'Almost certain'),
    ('impact'::matrix_dimension,      1, 'Ubetydelig',     'Insignificant'),
    ('impact'::matrix_dimension,      2, 'Mindre',         'Minor'),
    ('impact'::matrix_dimension,      3, 'Moderat',        'Moderate'),
    ('impact'::matrix_dimension,      4, 'Alvorlig',       'Major'),
    ('impact'::matrix_dimension,      5, 'Kritisk',        'Severe')
) AS x(dimension, level, label_da, label_en);

WITH v AS (
    SELECT id FROM product_template_versions WHERE version_no = 1
)
INSERT INTO product_template_matrix_cells
    (template_version_id, probability, impact, zone)
SELECT id, probability, impact, zone
FROM v
CROSS JOIN (VALUES
    (5,1,'yellow'::risk_zone),(5,2,'orange'::risk_zone),(5,3,'red'::risk_zone),(5,4,'red'::risk_zone),(5,5,'red'::risk_zone),
    (4,1,'yellow'::risk_zone),(4,2,'orange'::risk_zone),(4,3,'orange'::risk_zone),(4,4,'red'::risk_zone),(4,5,'red'::risk_zone),
    (3,1,'green'::risk_zone),(3,2,'yellow'::risk_zone),(3,3,'orange'::risk_zone),(3,4,'orange'::risk_zone),(3,5,'red'::risk_zone),
    (2,1,'green'::risk_zone),(2,2,'yellow'::risk_zone),(2,3,'yellow'::risk_zone),(2,4,'orange'::risk_zone),(2,5,'orange'::risk_zone),
    (1,1,'green'::risk_zone),(1,2,'green'::risk_zone),(1,3,'green'::risk_zone),(1,4,'yellow'::risk_zone),(1,5,'yellow'::risk_zone)
) AS x(probability, impact, zone);

WITH v AS (
    SELECT id FROM product_template_versions WHERE version_no = 1
)
INSERT INTO product_template_catalog_items
    (template_version_id, catalog_type, code, name_da, name_en, sort_order)
SELECT id, 'risk_category'::template_catalog_type, code, name_da, name_en, sort_order
FROM v
CROSS JOIN (VALUES
    ('strategic',          'Strategi',                 'Strategy',                 10),
    ('financial',          'Økonomi',                  'Financial',                20),
    ('schedule',           'Tidsplan',                 'Schedule',                 30),
    ('scope_quality',      'Omfang og kvalitet',       'Scope and quality',        40),
    ('technology',         'Teknologi',                'Technology',               50),
    ('operations',         'Drift',                    'Operations',               60),
    ('supplier',           'Leverandør',               'Supplier',                 70),
    ('legal_compliance',   'Jura og compliance',       'Legal and compliance',     80),
    ('people_organisation','Mennesker og organisation','People and organisation', 90),
    ('security_privacy',   'Sikkerhed og databeskyttelse','Security and privacy', 100)
) AS x(code, name_da, name_en, sort_order);

-- ---------------------------------------------------------------------------
-- Tenant, users, roles and organizational units
-- ---------------------------------------------------------------------------

CREATE TABLE tenants (
    row_version bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code                    text NOT NULL CHECK (code ~ '^[A-Z0-9][A-Z0-9_-]{1,30}$'),
    name                    text NOT NULL CHECK (btrim(name) <> ''),
    status                  tenant_status NOT NULL DEFAULT 'active',
    entra_directory_id      uuid,
    entra_client_id         uuid,
    uses_central_saas_app   boolean NOT NULL DEFAULT true,
    onboarding_completed_at timestamptz,
    template_version_id     uuid REFERENCES product_template_versions(id),
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_tenant_code UNIQUE (code),
    CONSTRAINT uq_tenant_id_pair UNIQUE (id),
    CONSTRAINT ck_tenant_entra_model CHECK (
        uses_central_saas_app OR entra_client_id IS NOT NULL
    )
);

CREATE UNIQUE INDEX uq_tenant_entra_directory
    ON tenants (entra_directory_id)
    WHERE entra_directory_id IS NOT NULL;

CREATE TABLE tenant_branding (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id          uuid PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    logo_url           text,
    primary_color      text NOT NULL DEFAULT '#1F4E78',
    updated_at         timestamptz NOT NULL DEFAULT now(),
    updated_by         uuid,
    CONSTRAINT ck_branding_logo_url CHECK (logo_url IS NULL OR logo_url ~* '^https://'),
    CONSTRAINT ck_branding_primary_color CHECK (primary_color ~ '^#[0-9A-Fa-f]{6}$')
);

CREATE TABLE users (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    entra_tenant_id     uuid NOT NULL,
    entra_object_id     uuid NOT NULL,
    user_principal_name text,
    email               text,
    display_name        text NOT NULL CHECK (btrim(display_name) <> ''),
    preferred_language  preferred_language NOT NULL DEFAULT 'da',
    status              user_status NOT NULL DEFAULT 'active',
    deactivated_at      timestamptz,
    anonymized_at       timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_users_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT uq_users_entra_identity UNIQUE (tenant_id, entra_tenant_id, entra_object_id),
    CONSTRAINT ck_user_lifecycle CHECK (
        (status = 'active' AND deactivated_at IS NULL AND anonymized_at IS NULL)
        OR (status = 'deactivated' AND deactivated_at IS NOT NULL AND anonymized_at IS NULL)
        OR (status = 'anonymized' AND deactivated_at IS NOT NULL AND anonymized_at IS NOT NULL)
    ),
    CONSTRAINT ck_anonymized_identity CHECK (
        status <> 'anonymized'
        OR (email IS NULL AND user_principal_name IS NULL)
    )
);

ALTER TABLE tenant_branding
    ADD CONSTRAINT fk_branding_updated_by
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE tenant_user_roles (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id         uuid NOT NULL,
    role            tenant_role NOT NULL,
    granted_at      timestamptz NOT NULL DEFAULT now(),
    granted_by      uuid,
    PRIMARY KEY (tenant_id, user_id, role),
    FOREIGN KEY (tenant_id, user_id) REFERENCES users(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, granted_by) REFERENCES users(tenant_id, id)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE organizational_units (
    description text,
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id             uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    unit_type             unit_type NOT NULL,
    parent_program_id     uuid,
    code                  text NOT NULL CHECK (code ~ '^[A-Z0-9][A-Z0-9_-]{1,30}$'),
    name                  text NOT NULL CHECK (btrim(name) <> ''),
    primary_admin_user_id uuid NOT NULL,
    is_active             boolean NOT NULL DEFAULT true,
    created_at            timestamptz NOT NULL DEFAULT now(),
    created_by            uuid NOT NULL,
    updated_at            timestamptz NOT NULL DEFAULT now(),
    updated_by            uuid NOT NULL,
    CONSTRAINT uq_unit_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT uq_unit_code UNIQUE (tenant_id, code),
    CONSTRAINT ck_unit_parent_shape CHECK (
        (unit_type = 'program' AND parent_program_id IS NULL)
        OR unit_type = 'project'
    ),
    FOREIGN KEY (tenant_id, parent_program_id)
        REFERENCES organizational_units(tenant_id, id)
        DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY (tenant_id, primary_admin_user_id)
        REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by)
        REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by)
        REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_units_tenant_type_active
    ON organizational_units (tenant_id, unit_type, is_active);
CREATE INDEX ix_units_parent_program
    ON organizational_units (tenant_id, parent_program_id)
    WHERE parent_program_id IS NOT NULL;

CREATE TABLE unit_memberships (
    is_active boolean NOT NULL DEFAULT true,
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id       uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    unit_id         uuid NOT NULL,
    user_id         uuid NOT NULL,
    role            unit_role NOT NULL,
    granted_at      timestamptz NOT NULL DEFAULT now(),
    granted_by      uuid NOT NULL,
    PRIMARY KEY (tenant_id, unit_id, user_id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, user_id) REFERENCES users(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, granted_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_unit_memberships_user
    ON unit_memberships (tenant_id, user_id, unit_id);

-- ---------------------------------------------------------------------------
-- Risk Objectives and categories
-- ---------------------------------------------------------------------------

CREATE TABLE risk_objectives (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    unit_id          uuid,
    name             text NOT NULL CHECK (btrim(name) <> ''),
    normalized_name  text GENERATED ALWAYS AS (lower(btrim(name))) STORED,
    description      text,
    is_active        boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now(),
    created_by       uuid NOT NULL,
    updated_at       timestamptz NOT NULL DEFAULT now(),
    updated_by       uuid NOT NULL,
    CONSTRAINT uq_objective_tenant_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
);

CREATE UNIQUE INDEX uq_objective_tenant_name
    ON risk_objectives (tenant_id, normalized_name)
    WHERE unit_id IS NULL;
CREATE UNIQUE INDEX uq_objective_unit_name
    ON risk_objectives (tenant_id, unit_id, normalized_name)
    WHERE unit_id IS NOT NULL;
CREATE INDEX ix_objectives_available
    ON risk_objectives (tenant_id, unit_id, is_active);

CREATE TABLE risk_categories (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    unit_id             uuid,
    parent_category_id  uuid,
    code                text,
    name                text NOT NULL CHECK (btrim(name) <> ''),
    normalized_name     text GENERATED ALWAYS AS (lower(btrim(name))) STORED,
    description         text,
    is_active           boolean NOT NULL DEFAULT true,
    created_at          timestamptz NOT NULL DEFAULT now(),
    created_by          uuid NOT NULL,
    updated_at          timestamptz NOT NULL DEFAULT now(),
    updated_by          uuid NOT NULL,
    CONSTRAINT uq_category_tenant_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, parent_category_id) REFERENCES risk_categories(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id),
    CONSTRAINT ck_category_parent_scope CHECK (
        parent_category_id IS NULL OR unit_id IS NOT NULL
    )
);

CREATE UNIQUE INDEX uq_category_tenant_name
    ON risk_categories (tenant_id, normalized_name)
    WHERE unit_id IS NULL;
CREATE UNIQUE INDEX uq_category_unit_name
    ON risk_categories (tenant_id, unit_id, normalized_name)
    WHERE unit_id IS NOT NULL;
CREATE UNIQUE INDEX uq_category_tenant_code
    ON risk_categories (tenant_id, code)
    WHERE unit_id IS NULL AND code IS NOT NULL;
CREATE INDEX ix_categories_available
    ON risk_categories (tenant_id, unit_id, is_active);

-- ---------------------------------------------------------------------------
-- Matrix configurations and immutable published versions
-- ---------------------------------------------------------------------------

CREATE TABLE matrix_configurations (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    unit_id          uuid,
    name             text NOT NULL CHECK (btrim(name) <> ''),
    is_active        boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now(),
    created_by       uuid NOT NULL,
    updated_at       timestamptz NOT NULL DEFAULT now(),
    updated_by       uuid NOT NULL,
    CONSTRAINT uq_matrix_config_tenant_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
);

CREATE UNIQUE INDEX uq_active_tenant_matrix_configuration
    ON matrix_configurations (tenant_id)
    WHERE unit_id IS NULL AND is_active;
CREATE UNIQUE INDEX uq_active_unit_matrix_configuration
    ON matrix_configurations (tenant_id, unit_id)
    WHERE unit_id IS NOT NULL AND is_active;

CREATE TABLE matrix_versions (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    configuration_id    uuid NOT NULL,
    version_no          integer NOT NULL CHECK (version_no > 0),
    status              matrix_version_status NOT NULL DEFAULT 'draft',
    change_note         text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    created_by          uuid NOT NULL,
    published_at        timestamptz,
    published_by        uuid,
    CONSTRAINT uq_matrix_version_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT uq_matrix_version_no UNIQUE (tenant_id, configuration_id, version_no),
    CONSTRAINT ck_matrix_version_publication CHECK (
        (status = 'draft' AND published_at IS NULL AND published_by IS NULL)
        OR (status = 'published' AND published_at IS NOT NULL AND published_by IS NOT NULL)
    ),
    FOREIGN KEY (tenant_id, configuration_id)
        REFERENCES matrix_configurations(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, published_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_matrix_versions_current
    ON matrix_versions (tenant_id, configuration_id, version_no DESC)
    WHERE status = 'published';

CREATE TABLE matrix_level_labels (
    tenant_id        uuid NOT NULL,
    matrix_version_id uuid NOT NULL,
    dimension        matrix_dimension NOT NULL,
    level            smallint NOT NULL CHECK (level BETWEEN 1 AND 5),
    label_da         text NOT NULL CHECK (btrim(label_da) <> ''),
    label_en         text NOT NULL CHECK (btrim(label_en) <> ''),
    description_da   text,
    description_en   text,
    PRIMARY KEY (tenant_id, matrix_version_id, dimension, level),
    FOREIGN KEY (tenant_id, matrix_version_id)
        REFERENCES matrix_versions(tenant_id, id) ON DELETE CASCADE
);

CREATE TABLE matrix_cells (
    tenant_id         uuid NOT NULL,
    matrix_version_id uuid NOT NULL,
    probability       smallint NOT NULL CHECK (probability BETWEEN 1 AND 5),
    impact            smallint NOT NULL CHECK (impact BETWEEN 1 AND 5),
    zone              risk_zone NOT NULL,
    PRIMARY KEY (tenant_id, matrix_version_id, probability, impact),
    FOREIGN KEY (tenant_id, matrix_version_id)
        REFERENCES matrix_versions(tenant_id, id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------------
-- Risks, IDs, status and ownership history
-- ---------------------------------------------------------------------------

CREATE TABLE unit_risk_counters (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id      uuid NOT NULL,
    unit_id        uuid NOT NULL,
    next_number    bigint NOT NULL DEFAULT 1 CHECK (next_number > 0),
    PRIMARY KEY (tenant_id, unit_id),
    FOREIGN KEY (tenant_id, unit_id)
        REFERENCES organizational_units(tenant_id, id) ON DELETE CASCADE
);

CREATE TABLE risks (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id             uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    business_id           text NOT NULL,
    origin_unit_id        uuid NOT NULL,
    owner_unit_id         uuid NOT NULL,
    risk_objective_id     uuid,
    risk_category_id      uuid,
    owner_user_id         uuid,
    title                 text NOT NULL CHECK (btrim(title) <> ''),
    risk_event            text,
    cause                 text,
    consequence           text,
    status                risk_status NOT NULL DEFAULT 'draft',
    next_review_date      date,
    closed_at             timestamptz,
    closed_by             uuid,
    closure_reason        text,
    deleted_at            timestamptz,
    deleted_by            uuid,
    created_at            timestamptz NOT NULL DEFAULT now(),
    created_by            uuid NOT NULL,
    updated_at            timestamptz NOT NULL DEFAULT now(),
    updated_by            uuid NOT NULL,
    CONSTRAINT uq_risk_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT uq_risk_business_id UNIQUE (tenant_id, business_id),
    CONSTRAINT ck_risk_activation_fields CHECK (
        status = 'draft'
        OR (
            risk_objective_id IS NOT NULL
            AND risk_category_id IS NOT NULL
            AND risk_event IS NOT NULL AND btrim(risk_event) <> ''
            AND cause IS NOT NULL AND btrim(cause) <> ''
            AND consequence IS NOT NULL AND btrim(consequence) <> ''
        )
    ),
    CONSTRAINT ck_risk_closed_fields CHECK (
        (status = 'closed'
         AND closed_at IS NOT NULL
         AND closed_by IS NOT NULL
         AND closure_reason IS NOT NULL
         AND btrim(closure_reason) <> '')
        OR (status <> 'closed'
            AND closed_at IS NULL
            AND closed_by IS NULL
            AND closure_reason IS NULL)
    ),
    CONSTRAINT ck_risk_soft_delete_fields CHECK (
        (deleted_at IS NULL AND deleted_by IS NULL)
        OR (deleted_at IS NOT NULL AND deleted_by IS NOT NULL)
    ),
    FOREIGN KEY (tenant_id, origin_unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, owner_unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, risk_objective_id) REFERENCES risk_objectives(tenant_id, id),
    FOREIGN KEY (tenant_id, risk_category_id) REFERENCES risk_categories(tenant_id, id),
    FOREIGN KEY (tenant_id, owner_user_id) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, closed_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, deleted_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_risks_register
    ON risks (tenant_id, owner_unit_id, status, business_id)
    WHERE deleted_at IS NULL;
CREATE INDEX ix_risks_matrix_active
    ON risks (tenant_id, owner_unit_id, id)
    WHERE deleted_at IS NULL AND status IN ('open', 'mitigating', 'accepted');
CREATE INDEX ix_risks_review_date
    ON risks (tenant_id, owner_unit_id, next_review_date)
    WHERE deleted_at IS NULL AND status IN ('open', 'mitigating', 'accepted');
CREATE INDEX ix_risks_owner_user
    ON risks (tenant_id, owner_user_id)
    WHERE owner_user_id IS NOT NULL AND deleted_at IS NULL;
CREATE INDEX ix_risks_search_title
    ON risks (tenant_id, lower(title));

CREATE TABLE risk_status_history (
    id              bigserial PRIMARY KEY,
    tenant_id       uuid NOT NULL,
    risk_id         uuid NOT NULL,
    from_status     risk_status,
    to_status       risk_status NOT NULL,
    reason          text,
    changed_at      timestamptz NOT NULL DEFAULT now(),
    changed_by      uuid NOT NULL,
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id),
    FOREIGN KEY (tenant_id, changed_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_risk_status_history
    ON risk_status_history (tenant_id, risk_id, changed_at DESC);

CREATE TABLE risk_ownership_history (
    id                    bigserial PRIMARY KEY,
    tenant_id             uuid NOT NULL,
    risk_id               uuid NOT NULL,
    from_owner_unit_id    uuid,
    to_owner_unit_id      uuid NOT NULL,
    changed_at            timestamptz NOT NULL DEFAULT now(),
    changed_by            uuid NOT NULL,
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id),
    FOREIGN KEY (tenant_id, from_owner_unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, to_owner_unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, changed_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE risk_unit_links (
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id       uuid NOT NULL,
    risk_id         uuid NOT NULL,
    unit_id         uuid NOT NULL,
    linked_at       timestamptz NOT NULL DEFAULT now(),
    linked_by       uuid NOT NULL,
    PRIMARY KEY (tenant_id, risk_id, unit_id),
    CONSTRAINT uq_risk_link_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, linked_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_risk_unit_links_unit
    ON risk_unit_links (tenant_id, unit_id, risk_id);

-- ---------------------------------------------------------------------------
-- Assessment drafts and immutable assessment history
-- ---------------------------------------------------------------------------

CREATE TABLE assessment_drafts (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id             uuid NOT NULL,
    risk_id               uuid NOT NULL,
    unit_id               uuid NOT NULL,
    matrix_version_id     uuid NOT NULL,
    inherent_probability  smallint CHECK (inherent_probability BETWEEN 1 AND 5),
    inherent_impact       smallint CHECK (inherent_impact BETWEEN 1 AND 5),
    inherent_rationale    text,
    residual_probability  smallint CHECK (residual_probability BETWEEN 1 AND 5),
    residual_impact       smallint CHECK (residual_impact BETWEEN 1 AND 5),
    residual_rationale    text,
    target_probability    smallint CHECK (target_probability BETWEEN 1 AND 5),
    target_impact         smallint CHECK (target_impact BETWEEN 1 AND 5),
    target_rationale      text,
    updated_at            timestamptz NOT NULL DEFAULT now(),
    updated_by            uuid NOT NULL,
    CONSTRAINT uq_assessment_draft_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT uq_assessment_draft_scope UNIQUE (tenant_id, risk_id, unit_id),
    CONSTRAINT ck_draft_target_pair CHECK (
        (target_probability IS NULL AND target_impact IS NULL AND target_rationale IS NULL)
        OR (target_probability IS NOT NULL AND target_impact IS NOT NULL)
    ),
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, matrix_version_id) REFERENCES matrix_versions(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE risk_assessments (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           uuid NOT NULL,
    risk_id             uuid NOT NULL,
    unit_id             uuid NOT NULL,
    version_no          integer NOT NULL CHECK (version_no > 0),
    matrix_version_id   uuid NOT NULL,
    assessed_at         timestamptz NOT NULL DEFAULT now(),
    assessed_by         uuid NOT NULL,
    CONSTRAINT uq_assessment_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT uq_assessment_version UNIQUE (tenant_id, risk_id, unit_id, version_no),
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, matrix_version_id) REFERENCES matrix_versions(tenant_id, id),
    FOREIGN KEY (tenant_id, assessed_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_assessments_latest
    ON risk_assessments (tenant_id, risk_id, unit_id, version_no DESC);
CREATE INDEX ix_assessments_unit_date
    ON risk_assessments (tenant_id, unit_id, assessed_at DESC);

CREATE TABLE risk_assessment_values (
    tenant_id        uuid NOT NULL,
    assessment_id    uuid NOT NULL,
    assessment_type  assessment_type NOT NULL,
    probability      smallint NOT NULL CHECK (probability BETWEEN 1 AND 5),
    impact           smallint NOT NULL CHECK (impact BETWEEN 1 AND 5),
    score            smallint GENERATED ALWAYS AS (probability * impact) STORED,
    zone              risk_zone NOT NULL,
    rationale         text NOT NULL CHECK (btrim(rationale) <> ''),
    PRIMARY KEY (tenant_id, assessment_id, assessment_type),
    FOREIGN KEY (tenant_id, assessment_id)
        REFERENCES risk_assessments(tenant_id, id) ON DELETE RESTRICT,
    CONSTRAINT ck_assessment_score CHECK (score BETWEEN 1 AND 25)
);

-- ---------------------------------------------------------------------------
-- Mitigating actions and action history
-- ---------------------------------------------------------------------------

CREATE TABLE mitigating_actions (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id            uuid NOT NULL,
    risk_id              uuid NOT NULL,
    scope                action_scope NOT NULL,
    unit_id              uuid,
    description          text NOT NULL CHECK (btrim(description) <> ''),
    responsible_user_id  uuid NOT NULL,
    deadline             date NOT NULL,
    status               action_status NOT NULL DEFAULT 'not_started',
    expected_effect      text NOT NULL CHECK (btrim(expected_effect) <> ''),
    completed_at         timestamptz,
    created_at           timestamptz NOT NULL DEFAULT now(),
    created_by           uuid NOT NULL,
    updated_at           timestamptz NOT NULL DEFAULT now(),
    updated_by           uuid NOT NULL,
    CONSTRAINT uq_action_tenant_id UNIQUE (tenant_id, id),
    CONSTRAINT ck_action_scope_unit CHECK (
        (scope = 'common' AND unit_id IS NULL)
        OR (scope = 'local' AND unit_id IS NOT NULL)
    ),
    CONSTRAINT ck_action_completion CHECK (
        (status = 'completed' AND completed_at IS NOT NULL)
        OR (status <> 'completed' AND completed_at IS NULL)
    ),
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, responsible_user_id) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_actions_dashboard
    ON mitigating_actions (tenant_id, status, deadline, risk_id)
    WHERE status IN ('not_started', 'in_progress');
CREATE INDEX ix_actions_risk
    ON mitigating_actions (tenant_id, risk_id, scope, unit_id);

CREATE TABLE action_unit_links (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id       uuid NOT NULL,
    action_id       uuid NOT NULL,
    unit_id         uuid NOT NULL,
    linked_at       timestamptz NOT NULL DEFAULT now(),
    linked_by       uuid NOT NULL,
    PRIMARY KEY (tenant_id, action_id, unit_id),
    FOREIGN KEY (tenant_id, action_id) REFERENCES mitigating_actions(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, linked_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE mitigating_action_history (
    id                   bigserial PRIMARY KEY,
    tenant_id            uuid NOT NULL,
    action_id            uuid NOT NULL,
    version_no           integer NOT NULL CHECK (version_no > 0),
    description          text NOT NULL,
    responsible_user_id  uuid NOT NULL,
    deadline             date NOT NULL,
    status               action_status NOT NULL,
    expected_effect      text NOT NULL,
    changed_at           timestamptz NOT NULL DEFAULT now(),
    changed_by           uuid NOT NULL,
    CONSTRAINT uq_action_history_version UNIQUE (tenant_id, action_id, version_no),
    FOREIGN KEY (tenant_id, action_id) REFERENCES mitigating_actions(tenant_id, id),
    FOREIGN KEY (tenant_id, responsible_user_id) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, changed_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE assessment_target_actions (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    tenant_id       uuid NOT NULL,
    assessment_id   uuid NOT NULL,
    action_id       uuid NOT NULL,
    linked_at       timestamptz NOT NULL DEFAULT now(),
    linked_by       uuid NOT NULL,
    PRIMARY KEY (tenant_id, assessment_id, action_id),
    FOREIGN KEY (tenant_id, assessment_id)
        REFERENCES risk_assessments(tenant_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, action_id)
        REFERENCES mitigating_actions(tenant_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (tenant_id, linked_by) REFERENCES users(tenant_id, id)
);

-- ---------------------------------------------------------------------------
-- Follow-up log, external documents, imports, retention and audit
-- ---------------------------------------------------------------------------

CREATE TABLE follow_up_entries (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       uuid NOT NULL,
    risk_id         uuid NOT NULL,
    entry_type      follow_up_type NOT NULL,
    body            text NOT NULL CHECK (btrim(body) <> ''),
    created_at      timestamptz NOT NULL DEFAULT now(),
    created_by      uuid NOT NULL,
    CONSTRAINT uq_follow_up_tenant_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_follow_up_risk_date
    ON follow_up_entries (tenant_id, risk_id, created_at DESC);

CREATE TABLE document_links (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       uuid NOT NULL,
    risk_id         uuid NOT NULL,
    title           text NOT NULL CHECK (btrim(title) <> ''),
    url             text NOT NULL CHECK (url ~* '^https://'),
    document_type   text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    created_by      uuid NOT NULL,
    CONSTRAINT uq_document_link_tenant_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, risk_id) REFERENCES risks(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_document_links_risk
    ON document_links (tenant_id, risk_id, created_at);

CREATE TABLE import_batches (
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '24 hours'),
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id             uuid NOT NULL,
    unit_id               uuid NOT NULL,
    filename              text NOT NULL CHECK (btrim(filename) <> ''),
    content_sha256        text NOT NULL CHECK (content_sha256 ~ '^[0-9a-fA-F]{64}$'),
    status                import_status NOT NULL DEFAULT 'uploaded',
    risk_count            integer NOT NULL DEFAULT 0 CHECK (risk_count >= 0),
    action_count          integer NOT NULL DEFAULT 0 CHECK (action_count >= 0),
    draft_count           integer NOT NULL DEFAULT 0 CHECK (draft_count >= 0),
    warning_count         integer NOT NULL DEFAULT 0 CHECK (warning_count >= 0),
    error_count           integer NOT NULL DEFAULT 0 CHECK (error_count >= 0),
    confirmed_at          timestamptz,
    completed_at          timestamptz,
    created_at            timestamptz NOT NULL DEFAULT now(),
    created_by            uuid NOT NULL,
    CONSTRAINT uq_import_batch_tenant_id UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_import_duplicate_detection
    ON import_batches (tenant_id, unit_id, lower(content_sha256), created_at DESC);

-- Tenant-scoped validated preview data for two-step synchronous import.
-- Each row is stored only after parser validation; never execute spreadsheet formulas.
CREATE TABLE import_staging_rows (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL,
    import_batch_id uuid NOT NULL,
    sheet_type text NOT NULL CHECK (sheet_type IN ('risks','actions')),
    row_number integer NOT NULL CHECK (row_number > 0),
    import_reference text,
    normalized_data jsonb NOT NULL,
    row_version bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_import_staging_tenant_id UNIQUE (tenant_id,id),
    CONSTRAINT uq_import_staging_row UNIQUE (tenant_id,import_batch_id,sheet_type,row_number),
    FOREIGN KEY (tenant_id,import_batch_id) REFERENCES import_batches(tenant_id,id) ON DELETE CASCADE
);
CREATE INDEX ix_import_staging_batch ON import_staging_rows(tenant_id,import_batch_id,sheet_type);

CREATE TABLE import_issues (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id              bigserial PRIMARY KEY,
    tenant_id       uuid NOT NULL,
    import_batch_id uuid NOT NULL,
    severity        import_issue_severity NOT NULL,
    sheet_name      text,
    row_number      integer CHECK (row_number IS NULL OR row_number > 0),
    column_name     text,
    issue_code      text NOT NULL CHECK (btrim(issue_code) <> ''),
    message         text NOT NULL CHECK (btrim(message) <> ''),
    FOREIGN KEY (tenant_id, import_batch_id)
        REFERENCES import_batches(tenant_id, id) ON DELETE CASCADE
);

CREATE TABLE import_catalog_resolutions (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id            uuid NOT NULL,
    import_batch_id      uuid NOT NULL,
    catalog_type         import_catalog_type NOT NULL,
    source_value         text NOT NULL CHECK (btrim(source_value) <> ''),
    normalized_value     text GENERATED ALWAYS AS (lower(btrim(source_value))) STORED,
    decision             import_catalog_decision NOT NULL,
    matched_objective_id uuid,
    matched_category_id  uuid,
    created_local_id     uuid,
    resolved_at          timestamptz NOT NULL DEFAULT now(),
    resolved_by          uuid NOT NULL,
    CONSTRAINT uq_import_catalog_value UNIQUE
        (tenant_id, import_batch_id, catalog_type, normalized_value),
    CONSTRAINT ck_import_catalog_target CHECK (
        (catalog_type = 'risk_objective' AND matched_category_id IS NULL)
        OR (catalog_type = 'risk_category' AND matched_objective_id IS NULL)
    ),
    FOREIGN KEY (tenant_id, import_batch_id)
        REFERENCES import_batches(tenant_id, id) ON DELETE CASCADE,
    FOREIGN KEY (tenant_id, matched_objective_id)
        REFERENCES risk_objectives(tenant_id, id),
    FOREIGN KEY (tenant_id, matched_category_id)
        REFERENCES risk_categories(tenant_id, id),
    FOREIGN KEY (tenant_id, resolved_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE retention_policies (
    row_version           bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    policy_name         text NOT NULL CHECK (btrim(policy_name) <> ''),
    entity_type         text NOT NULL CHECK (btrim(entity_type) <> ''),
    retention_months    integer CHECK (retention_months IS NULL OR retention_months > 0),
    is_enabled          boolean NOT NULL DEFAULT false,
    created_at          timestamptz NOT NULL DEFAULT now(),
    created_by          uuid NOT NULL,
    updated_at          timestamptz NOT NULL DEFAULT now(),
    updated_by          uuid NOT NULL,
    CONSTRAINT uq_retention_policy UNIQUE (tenant_id, entity_type),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, updated_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE audit_events (
    unit_id uuid,
    id                  bigserial PRIMARY KEY,
    tenant_id           uuid NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    actor_user_id       uuid,
    action_type         text NOT NULL CHECK (btrim(action_type) <> ''),
    object_type         text NOT NULL CHECK (btrim(object_type) <> ''),
    object_id           uuid,
    occurred_at         timestamptz NOT NULL DEFAULT now(),
    before_data         jsonb,
    after_data          jsonb,
    correlation_id      uuid,
    request_id          text,
    source_ip           inet,
    user_agent          text,
    FOREIGN KEY (tenant_id, actor_user_id) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, unit_id) REFERENCES organizational_units(tenant_id, id)
);

CREATE TABLE user_anonymization_events (
    id                  bigserial PRIMARY KEY,
    tenant_id           uuid NOT NULL,
    user_id             uuid NOT NULL,
    event_type          text NOT NULL CHECK (event_type IN ('deactivated', 'anonymized')),
    reason              text NOT NULL CHECK (btrim(reason) <> ''),
    occurred_at         timestamptz NOT NULL DEFAULT now(),
    performed_by        uuid NOT NULL,
    FOREIGN KEY (tenant_id, user_id) REFERENCES users(tenant_id, id),
    FOREIGN KEY (tenant_id, performed_by) REFERENCES users(tenant_id, id)
);

CREATE INDEX ix_user_anonymization_events
    ON user_anonymization_events (tenant_id, user_id, occurred_at DESC);

CREATE INDEX ix_audit_events_object
    ON audit_events (tenant_id, object_type, object_id, occurred_at DESC);
CREATE INDEX ix_audit_events_actor
    ON audit_events (tenant_id, actor_user_id, occurred_at DESC)
    WHERE actor_user_id IS NOT NULL;
CREATE INDEX ix_audit_events_correlation
    ON audit_events (tenant_id, correlation_id)
    WHERE correlation_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Trigger functions: timestamps, validation, history and immutability
-- ---------------------------------------------------------------------------

CREATE FUNCTION set_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE FUNCTION prevent_row_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION '% is append-only; % is not permitted', TG_TABLE_NAME, TG_OP
        USING ERRCODE = '55000';
END;
$$;

CREATE FUNCTION validate_organizational_unit()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    parent_type unit_type;
BEGIN
    IF NEW.unit_type = 'program' AND NEW.parent_program_id IS NOT NULL THEN
        RAISE EXCEPTION 'A program cannot have a parent program';
    END IF;

    IF NEW.parent_program_id IS NOT NULL THEN
        SELECT unit_type INTO parent_type
        FROM organizational_units
        WHERE tenant_id = NEW.tenant_id AND id = NEW.parent_program_id;

        IF parent_type IS DISTINCT FROM 'program'::unit_type THEN
            RAISE EXCEPTION 'parent_program_id must reference a program in the same tenant';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE FUNCTION validate_unit_primary_admin()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM unit_memberships um
        WHERE um.tenant_id = NEW.tenant_id
          AND um.unit_id = NEW.id
          AND um.user_id = NEW.primary_admin_user_id
          AND um.role = 'unit_admin'
    ) THEN
        RAISE EXCEPTION 'primary_admin_user_id must be a unit_admin for the unit';
    END IF;
    RETURN NULL;
END;
$$;

CREATE FUNCTION validate_category_parent()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    parent_unit uuid;
BEGIN
    IF NEW.parent_category_id IS NOT NULL THEN
        SELECT unit_id INTO parent_unit
        FROM risk_categories
        WHERE tenant_id = NEW.tenant_id AND id = NEW.parent_category_id;

        IF NOT FOUND OR parent_unit IS NOT NULL THEN
            RAISE EXCEPTION 'A local category parent must be a tenant-level category';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION prevent_catalog_delete()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION '% rows must be deactivated, not deleted', TG_TABLE_NAME
        USING ERRCODE = '55000';
END;
$$;

CREATE FUNCTION validate_matrix_version_change()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    cell_count integer;
    label_count integer;
BEGIN
    IF OLD.status = 'published' THEN
        RAISE EXCEPTION 'Published matrix versions are immutable';
    END IF;

    IF NEW.status = 'published' THEN
        SELECT count(*) INTO cell_count
        FROM matrix_cells
        WHERE tenant_id = NEW.tenant_id AND matrix_version_id = NEW.id;

        SELECT count(*) INTO label_count
        FROM matrix_level_labels
        WHERE tenant_id = NEW.tenant_id AND matrix_version_id = NEW.id;

        IF cell_count <> 25 THEN
            RAISE EXCEPTION 'A matrix version requires exactly 25 cells; found %', cell_count;
        END IF;
        IF label_count <> 10 THEN
            RAISE EXCEPTION 'A matrix version requires 10 level labels; found %', label_count;
        END IF;

        NEW.published_at := COALESCE(NEW.published_at, now());
        IF NEW.published_by IS NULL THEN
            RAISE EXCEPTION 'published_by is required when publishing a matrix version';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE FUNCTION prevent_published_matrix_component_change()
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

CREATE FUNCTION prevent_published_matrix_version_change()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status = 'published' THEN
        RAISE EXCEPTION 'Published matrix versions are immutable';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION assign_risk_business_id()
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

CREATE FUNCTION validate_risk_write()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    objective_active boolean;
    category_active boolean;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.business_id IS DISTINCT FROM OLD.business_id
           OR NEW.origin_unit_id IS DISTINCT FROM OLD.origin_unit_id THEN
            RAISE EXCEPTION 'Risk business ID and origin unit are immutable';
        END IF;

        IF OLD.status = 'closed' AND NEW.status <> 'closed' AND NEW.status <> 'open' THEN
            RAISE EXCEPTION 'A closed risk can only be reopened to Open';
        END IF;
    END IF;

    IF NEW.owner_user_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM unit_memberships um
        WHERE um.tenant_id = NEW.tenant_id
          AND um.unit_id = NEW.owner_unit_id
          AND um.user_id = NEW.owner_user_id
    ) THEN
        RAISE EXCEPTION 'The named risk owner must be a member of the owner unit';
    END IF;

    IF NEW.status <> 'draft' THEN
        IF TG_OP = 'INSERT'
           OR OLD.status = 'draft'
           OR NEW.risk_objective_id IS DISTINCT FROM OLD.risk_objective_id THEN
            SELECT is_active INTO objective_active
            FROM risk_objectives
            WHERE tenant_id = NEW.tenant_id AND id = NEW.risk_objective_id;
            IF objective_active IS DISTINCT FROM true THEN
                RAISE EXCEPTION 'The selected Risk Objective is inactive or missing';
            END IF;
        END IF;

        IF TG_OP = 'INSERT'
           OR OLD.status = 'draft'
           OR NEW.risk_category_id IS DISTINCT FROM OLD.risk_category_id THEN
            SELECT is_active INTO category_active
            FROM risk_categories
            WHERE tenant_id = NEW.tenant_id AND id = NEW.risk_category_id;
            IF category_active IS DISTINCT FROM true THEN
                RAISE EXCEPTION 'The selected risk category is inactive or missing';
            END IF;
        END IF;
    END IF;

    IF TG_OP = 'UPDATE' AND OLD.status <> 'closed' AND NEW.status = 'closed' THEN
        NEW.closed_at := COALESCE(NEW.closed_at, now());
        NEW.closed_by := COALESCE(NEW.closed_by, NEW.updated_by);
        IF NEW.closure_reason IS NULL OR btrim(NEW.closure_reason) = '' THEN
            RAISE EXCEPTION 'Closing a risk requires a closure reason';
        END IF;
    ELSIF TG_OP = 'UPDATE' AND OLD.status = 'closed' AND NEW.status = 'open' THEN
        NEW.closed_at := NULL;
        NEW.closed_by := NULL;
        NEW.closure_reason := NULL;
    END IF;

    RETURN NEW;
END;
$$;

CREATE FUNCTION validate_risk_activation_assessment()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.status <> 'draft' AND NOT EXISTS (
        SELECT 1
        FROM risk_assessments a
        JOIN risk_assessment_values i
          ON i.tenant_id = a.tenant_id
         AND i.assessment_id = a.id
         AND i.assessment_type = 'inherent'
        JOIN risk_assessment_values r
          ON r.tenant_id = a.tenant_id
         AND r.assessment_id = a.id
         AND r.assessment_type = 'residual'
        WHERE a.tenant_id = NEW.tenant_id
          AND a.risk_id = NEW.id
          AND a.unit_id = NEW.owner_unit_id
    ) THEN
        RAISE EXCEPTION 'An active risk requires a saved owner-unit assessment with Inherent and Residual values';
    END IF;
    RETURN NULL;
END;
$$;

CREATE FUNCTION validate_risk_catalog_scope()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    objective_unit uuid;
    category_unit uuid;
BEGIN
    IF NEW.risk_objective_id IS NOT NULL THEN
        SELECT unit_id INTO objective_unit
        FROM risk_objectives
        WHERE tenant_id = NEW.tenant_id AND id = NEW.risk_objective_id;
        IF NOT FOUND OR (objective_unit IS NOT NULL AND objective_unit <> NEW.owner_unit_id) THEN
            RAISE EXCEPTION 'Risk Objective must be tenant-level or local to the owner unit';
        END IF;
    END IF;

    IF NEW.risk_category_id IS NOT NULL THEN
        SELECT unit_id INTO category_unit
        FROM risk_categories
        WHERE tenant_id = NEW.tenant_id AND id = NEW.risk_category_id;
        IF NOT FOUND OR (category_unit IS NOT NULL AND category_unit <> NEW.owner_unit_id) THEN
            RAISE EXCEPTION 'Risk category must be tenant-level or local to the owner unit';
        END IF;
    END IF;
    RETURN NULL;
END;
$$;

CREATE FUNCTION record_risk_history()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO risk_status_history
            (tenant_id, risk_id, from_status, to_status, reason, changed_by)
        VALUES
            (NEW.tenant_id, NEW.id,
             CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE OLD.status END,
             NEW.status,
             CASE WHEN NEW.status = 'closed' THEN NEW.closure_reason ELSE NULLIF(current_setting('app.status_reason', true),'') END,
             NEW.updated_by);
    END IF;

    IF TG_OP = 'INSERT' OR NEW.owner_unit_id IS DISTINCT FROM OLD.owner_unit_id THEN
        INSERT INTO risk_ownership_history
            (tenant_id, risk_id, from_owner_unit_id, to_owner_unit_id, changed_by)
        VALUES
            (NEW.tenant_id, NEW.id,
             CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE OLD.owner_unit_id END,
             NEW.owner_unit_id, NEW.updated_by);
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION validate_risk_unit_link()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM risks r
        WHERE r.tenant_id = NEW.tenant_id
          AND r.id = NEW.risk_id
          AND r.owner_unit_id = NEW.unit_id
    ) THEN
        RAISE EXCEPTION 'The owner unit cannot also be a linked unit';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION effective_matrix_version_id(p_tenant uuid, p_unit uuid)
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

CREATE FUNCTION validate_assessment_scope()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    expected_matrix uuid;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM risks r
        WHERE r.tenant_id = NEW.tenant_id
          AND r.id = NEW.risk_id
          AND (
              r.owner_unit_id = NEW.unit_id
              OR EXISTS (
                  SELECT 1 FROM risk_unit_links l
                  WHERE l.tenant_id = r.tenant_id
                    AND l.risk_id = r.id
                    AND l.unit_id = NEW.unit_id
              )
          )
    ) THEN
        RAISE EXCEPTION 'Assessment unit must own or be linked to the risk';
    END IF;

    expected_matrix := effective_matrix_version_id(NEW.tenant_id, NEW.unit_id);
    IF expected_matrix IS NULL THEN
        RAISE EXCEPTION 'No published effective matrix exists for the assessment unit';
    END IF;
    IF NEW.matrix_version_id <> expected_matrix THEN
        RAISE EXCEPTION 'Assessment must use the currently effective matrix version';
    END IF;

    RETURN NEW;
END;
$$;

CREATE FUNCTION assign_assessment_version()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(
        hashtextextended(NEW.tenant_id::text || ':' || NEW.risk_id::text || ':' || NEW.unit_id::text, 0)
    );

    SELECT COALESCE(max(version_no), 0) + 1
    INTO NEW.version_no
    FROM risk_assessments
    WHERE tenant_id = NEW.tenant_id
      AND risk_id = NEW.risk_id
      AND unit_id = NEW.unit_id;

    RETURN NEW;
END;
$$;

CREATE FUNCTION set_assessment_zone()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    version_id uuid;
    resolved_zone risk_zone;
BEGIN
    SELECT matrix_version_id INTO version_id
    FROM risk_assessments
    WHERE tenant_id = NEW.tenant_id AND id = NEW.assessment_id;

    SELECT zone INTO resolved_zone
    FROM matrix_cells
    WHERE tenant_id = NEW.tenant_id
      AND matrix_version_id = version_id
      AND probability = NEW.probability
      AND impact = NEW.impact;

    IF resolved_zone IS NULL THEN
        RAISE EXCEPTION 'No matrix cell exists for probability % and impact %', NEW.probability, NEW.impact;
    END IF;

    NEW.zone := resolved_zone;
    RETURN NEW;
END;
$$;

CREATE FUNCTION validate_assessment_completeness()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    inherent_count integer;
    residual_count integer;
    target_count integer;
    target_action_count integer;
BEGIN
    SELECT
        count(*) FILTER (WHERE assessment_type = 'inherent'),
        count(*) FILTER (WHERE assessment_type = 'residual'),
        count(*) FILTER (WHERE assessment_type = 'target')
    INTO inherent_count, residual_count, target_count
    FROM risk_assessment_values
    WHERE tenant_id = NEW.tenant_id AND assessment_id = NEW.id;

    SELECT count(*) INTO target_action_count
    FROM assessment_target_actions
    WHERE tenant_id = NEW.tenant_id AND assessment_id = NEW.id;

    IF inherent_count <> 1 OR residual_count <> 1 OR target_count > 1 THEN
        RAISE EXCEPTION 'A saved assessment requires one Inherent, one Residual and at most one Target value';
    END IF;
    IF target_count = 1 AND target_action_count = 0 THEN
        RAISE EXCEPTION 'A Target assessment must reference at least one mitigating action';
    END IF;
    IF target_count = 0 AND target_action_count <> 0 THEN
        RAISE EXCEPTION 'Mitigating-action references require a Target assessment';
    END IF;
    RETURN NULL;
END;
$$;

CREATE FUNCTION validate_assessment_target_action()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    assessment_risk uuid;
    action_risk uuid;
BEGIN
    SELECT risk_id INTO assessment_risk
    FROM risk_assessments
    WHERE tenant_id = NEW.tenant_id AND id = NEW.assessment_id;

    SELECT risk_id INTO action_risk
    FROM mitigating_actions
    WHERE tenant_id = NEW.tenant_id AND id = NEW.action_id;

    IF assessment_risk IS NULL OR action_risk IS NULL OR assessment_risk <> action_risk THEN
        RAISE EXCEPTION 'A Target assessment can only reference actions for the same risk';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM risk_assessment_values v
        WHERE v.tenant_id = NEW.tenant_id
          AND v.assessment_id = NEW.assessment_id
          AND v.assessment_type = 'target'
    ) THEN
        RAISE EXCEPTION 'A mitigating-action reference requires a Target assessment value';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION validate_action_scope()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.scope = 'local' AND NOT EXISTS (
        SELECT 1 FROM risks r
        WHERE r.tenant_id = NEW.tenant_id
          AND r.id = NEW.risk_id
          AND (
              r.owner_unit_id = NEW.unit_id
              OR EXISTS (
                  SELECT 1 FROM risk_unit_links l
                  WHERE l.tenant_id = r.tenant_id
                    AND l.risk_id = r.id
                    AND l.unit_id = NEW.unit_id
              )
          )
    ) THEN
        RAISE EXCEPTION 'A local action unit must own or be linked to the risk';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION validate_action_unit_link()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    action_scope_value action_scope;
    action_risk uuid;
BEGIN
    SELECT scope, risk_id INTO action_scope_value, action_risk
    FROM mitigating_actions
    WHERE tenant_id = NEW.tenant_id AND id = NEW.action_id;

    IF action_scope_value <> 'common' THEN
        RAISE EXCEPTION 'Only common actions can have action-unit links';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM risks r
        WHERE r.tenant_id = NEW.tenant_id
          AND r.id = action_risk
          AND (
              r.owner_unit_id = NEW.unit_id
              OR EXISTS (
                  SELECT 1 FROM risk_unit_links l
                  WHERE l.tenant_id = r.tenant_id
                    AND l.risk_id = r.id
                    AND l.unit_id = NEW.unit_id
              )
          )
    ) THEN
        RAISE EXCEPTION 'Action-unit link must reference the risk owner or a linked unit';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION record_action_history()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    next_version integer;
BEGIN
    SELECT COALESCE(max(version_no), 0) + 1 INTO next_version
    FROM mitigating_action_history
    WHERE tenant_id = NEW.tenant_id AND action_id = NEW.id;

    INSERT INTO mitigating_action_history
        (tenant_id, action_id, version_no, description, responsible_user_id,
         deadline, status, expected_effect, changed_by)
    VALUES
        (NEW.tenant_id, NEW.id, next_version, NEW.description,
         NEW.responsible_user_id, NEW.deadline, NEW.status,
         NEW.expected_effect, NEW.updated_by);
    RETURN NEW;
END;
$$;

-- ---------------------------------------------------------------------------
-- Triggers
-- ---------------------------------------------------------------------------

CREATE TRIGGER trg_tenants_updated_at
BEFORE UPDATE ON tenants
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_branding_updated_at
BEFORE UPDATE ON tenant_branding
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_users_updated_at
BEFORE UPDATE ON users
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_units_validate
BEFORE INSERT OR UPDATE ON organizational_units
FOR EACH ROW EXECUTE FUNCTION validate_organizational_unit();

CREATE CONSTRAINT TRIGGER trg_units_primary_admin
AFTER INSERT OR UPDATE ON organizational_units
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION validate_unit_primary_admin();

CREATE TRIGGER trg_units_updated_at
BEFORE UPDATE ON organizational_units
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_objectives_updated_at
BEFORE UPDATE ON risk_objectives
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_objectives_no_delete
BEFORE DELETE ON risk_objectives
FOR EACH ROW EXECUTE FUNCTION prevent_catalog_delete();

CREATE TRIGGER trg_categories_validate_parent
BEFORE INSERT OR UPDATE OF parent_category_id, unit_id ON risk_categories
FOR EACH ROW EXECUTE FUNCTION validate_category_parent();

CREATE TRIGGER trg_categories_updated_at
BEFORE UPDATE ON risk_categories
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_categories_no_delete
BEFORE DELETE ON risk_categories
FOR EACH ROW EXECUTE FUNCTION prevent_catalog_delete();

CREATE TRIGGER trg_matrix_config_updated_at
BEFORE UPDATE ON matrix_configurations
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_matrix_version_publish
BEFORE UPDATE OF status ON matrix_versions
FOR EACH ROW EXECUTE FUNCTION validate_matrix_version_change();

CREATE TRIGGER trg_matrix_version_immutable
BEFORE UPDATE OR DELETE ON matrix_versions
FOR EACH ROW EXECUTE FUNCTION prevent_published_matrix_version_change();

CREATE TRIGGER trg_matrix_cells_immutable
BEFORE INSERT OR UPDATE OR DELETE ON matrix_cells
FOR EACH ROW EXECUTE FUNCTION prevent_published_matrix_component_change();

CREATE TRIGGER trg_matrix_labels_immutable
BEFORE INSERT OR UPDATE OR DELETE ON matrix_level_labels
FOR EACH ROW EXECUTE FUNCTION prevent_published_matrix_component_change();

CREATE TRIGGER trg_risk_assign_id
BEFORE INSERT ON risks
FOR EACH ROW EXECUTE FUNCTION assign_risk_business_id();

CREATE TRIGGER trg_risk_validate_write
BEFORE INSERT OR UPDATE ON risks
FOR EACH ROW EXECUTE FUNCTION validate_risk_write();

CREATE CONSTRAINT TRIGGER trg_risk_validate_catalog_scope
AFTER INSERT OR UPDATE ON risks
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION validate_risk_catalog_scope();

CREATE CONSTRAINT TRIGGER trg_risk_validate_activation_assessment
AFTER INSERT OR UPDATE ON risks
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION validate_risk_activation_assessment();

CREATE TRIGGER trg_risk_updated_at
BEFORE UPDATE ON risks
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_risk_history
AFTER INSERT OR UPDATE OF status, owner_unit_id ON risks
FOR EACH ROW EXECUTE FUNCTION record_risk_history();

CREATE TRIGGER trg_risk_link_validate
BEFORE INSERT OR UPDATE ON risk_unit_links
FOR EACH ROW EXECUTE FUNCTION validate_risk_unit_link();

CREATE TRIGGER trg_assessment_draft_scope
BEFORE INSERT OR UPDATE ON assessment_drafts
FOR EACH ROW EXECUTE FUNCTION validate_assessment_scope();

CREATE TRIGGER trg_assessment_draft_updated_at
BEFORE UPDATE ON assessment_drafts
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_assessment_assign_version
BEFORE INSERT ON risk_assessments
FOR EACH ROW EXECUTE FUNCTION assign_assessment_version();

CREATE TRIGGER trg_assessment_validate_scope
BEFORE INSERT ON risk_assessments
FOR EACH ROW EXECUTE FUNCTION validate_assessment_scope();

CREATE CONSTRAINT TRIGGER trg_assessment_validate_completeness
AFTER INSERT ON risk_assessments
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION validate_assessment_completeness();

CREATE TRIGGER trg_assessments_immutable
BEFORE UPDATE OR DELETE ON risk_assessments
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_assessment_values_set_zone
BEFORE INSERT ON risk_assessment_values
FOR EACH ROW EXECUTE FUNCTION set_assessment_zone();

CREATE TRIGGER trg_assessment_values_immutable
BEFORE UPDATE OR DELETE ON risk_assessment_values
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_assessment_target_action_validate
BEFORE INSERT ON assessment_target_actions
FOR EACH ROW EXECUTE FUNCTION validate_assessment_target_action();

CREATE TRIGGER trg_assessment_target_actions_immutable
BEFORE UPDATE OR DELETE ON assessment_target_actions
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_actions_validate_scope
BEFORE INSERT OR UPDATE OF risk_id, scope, unit_id ON mitigating_actions
FOR EACH ROW EXECUTE FUNCTION validate_action_scope();

CREATE TRIGGER trg_actions_updated_at
BEFORE UPDATE ON mitigating_actions
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_actions_history
AFTER INSERT OR UPDATE OF description, responsible_user_id, deadline, status, expected_effect
ON mitigating_actions
FOR EACH ROW EXECUTE FUNCTION record_action_history();

CREATE TRIGGER trg_action_unit_link_validate
BEFORE INSERT OR UPDATE ON action_unit_links
FOR EACH ROW EXECUTE FUNCTION validate_action_unit_link();

CREATE TRIGGER trg_action_history_immutable
BEFORE UPDATE OR DELETE ON mitigating_action_history
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_follow_up_immutable
BEFORE UPDATE OR DELETE ON follow_up_entries
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_retention_updated_at
BEFORE UPDATE ON retention_policies
FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_audit_events_immutable
BEFORE UPDATE OR DELETE ON audit_events
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_user_anonymization_events_immutable
BEFORE UPDATE OR DELETE ON user_anonymization_events
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_status_history_immutable
BEFORE UPDATE OR DELETE ON risk_status_history
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TRIGGER trg_ownership_history_immutable
BEFORE UPDATE OR DELETE ON risk_ownership_history
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

-- ---------------------------------------------------------------------------
-- Read models
-- ---------------------------------------------------------------------------

CREATE VIEW v_effective_matrix_versions AS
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

CREATE VIEW v_current_risk_assessments AS
SELECT DISTINCT ON (tenant_id, risk_id, unit_id)
    id,
    tenant_id,
    risk_id,
    unit_id,
    version_no,
    matrix_version_id,
    assessed_at,
    assessed_by
FROM risk_assessments
ORDER BY tenant_id, risk_id, unit_id, version_no DESC;

CREATE VIEW v_current_risk_assessment_values AS
SELECT
    a.tenant_id,
    a.risk_id,
    a.unit_id,
    a.id AS assessment_id,
    a.version_no,
    a.assessed_at,
    v.assessment_type,
    v.probability,
    v.impact,
    v.score,
    v.zone,
    v.rationale,
    current_cell.zone AS current_zone,
    emv.matrix_version_id AS current_matrix_version_id
FROM v_current_risk_assessments a
JOIN risk_assessment_values v
  ON v.tenant_id = a.tenant_id AND v.assessment_id = a.id
LEFT JOIN v_effective_matrix_versions emv
  ON emv.tenant_id = a.tenant_id AND emv.unit_id = a.unit_id
LEFT JOIN matrix_cells current_cell
  ON current_cell.tenant_id = a.tenant_id
 AND current_cell.matrix_version_id = emv.matrix_version_id
 AND current_cell.probability = v.probability
 AND current_cell.impact = v.impact;

CREATE VIEW v_owned_risk_register AS
SELECT
    r.tenant_id,
    r.owner_unit_id AS unit_id,
    r.id AS risk_id,
    r.business_id,
    r.title,
    r.status,
    r.risk_objective_id,
    r.risk_category_id,
    r.owner_user_id,
    r.next_review_date,
    r.created_at,
    r.updated_at
FROM risks r
WHERE r.deleted_at IS NULL;

CREATE VIEW v_linked_risk_register AS
SELECT
    l.tenant_id,
    l.unit_id,
    r.id AS risk_id,
    r.owner_unit_id,
    r.business_id,
    r.title,
    r.status,
    l.linked_at,
    CASE WHEN a.id IS NULL THEN 'not_assessed' ELSE 'assessed' END AS local_assessment_status
FROM risk_unit_links l
JOIN risks r
  ON r.tenant_id = l.tenant_id AND r.id = l.risk_id
LEFT JOIN v_current_risk_assessments a
  ON a.tenant_id = l.tenant_id
 AND a.risk_id = l.risk_id
 AND a.unit_id = l.unit_id
WHERE r.deleted_at IS NULL;

-- ---------------------------------------------------------------------------
-- Contract extension v2: concurrency and synchronous request processing
-- ---------------------------------------------------------------------------

CREATE FUNCTION bump_row_version() RETURNS trigger
LANGUAGE plpgsql SET search_path = risk_management, pg_temp AS $$
BEGIN
  NEW.row_version := OLD.row_version + 1;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_tenants_row_version BEFORE UPDATE ON tenants FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_import_staging_rows_row_version BEFORE UPDATE ON import_staging_rows FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_tenant_branding_row_version BEFORE UPDATE ON tenant_branding
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_users_row_version BEFORE UPDATE ON users
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_tenant_user_roles_row_version BEFORE UPDATE ON tenant_user_roles
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_organizational_units_row_version BEFORE UPDATE ON organizational_units
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_unit_memberships_row_version BEFORE UPDATE ON unit_memberships
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_risk_objectives_row_version BEFORE UPDATE ON risk_objectives
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_risk_categories_row_version BEFORE UPDATE ON risk_categories
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_matrix_configurations_row_version BEFORE UPDATE ON matrix_configurations
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_matrix_versions_row_version BEFORE UPDATE ON matrix_versions
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_unit_risk_counters_row_version BEFORE UPDATE ON unit_risk_counters
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_risks_row_version BEFORE UPDATE ON risks
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_risk_unit_links_row_version BEFORE UPDATE ON risk_unit_links
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_assessment_drafts_row_version BEFORE UPDATE ON assessment_drafts
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_mitigating_actions_row_version BEFORE UPDATE ON mitigating_actions
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_action_unit_links_row_version BEFORE UPDATE ON action_unit_links
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_assessment_target_actions_row_version BEFORE UPDATE ON assessment_target_actions
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_document_links_row_version BEFORE UPDATE ON document_links
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_import_batches_row_version BEFORE UPDATE ON import_batches
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_import_issues_row_version BEFORE UPDATE ON import_issues
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_import_catalog_resolutions_row_version BEFORE UPDATE ON import_catalog_resolutions
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();
CREATE TRIGGER trg_retention_policies_row_version BEFORE UPDATE ON retention_policies
 FOR EACH ROW EXECUTE FUNCTION bump_row_version();

-- All import and export operations run synchronously in FastAPI.
-- FastAPI sets app.status_reason with SET LOCAL only for a status-change transaction.
-- Missing/invalid tenant context fails closed (NULLIF -> NULL comparison).
ALTER TABLE tenant_branding ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_branding FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_tenant_branding ON tenant_branding
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_users ON users
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE tenant_user_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_user_roles FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_tenant_user_roles ON tenant_user_roles
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE organizational_units ENABLE ROW LEVEL SECURITY;
ALTER TABLE organizational_units FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_organizational_units ON organizational_units
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE unit_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE unit_memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_unit_memberships ON unit_memberships
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_objectives ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_objectives FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_objectives ON risk_objectives
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_categories FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_categories ON risk_categories
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE matrix_configurations ENABLE ROW LEVEL SECURITY;
ALTER TABLE matrix_configurations FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_matrix_configurations ON matrix_configurations
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE matrix_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE matrix_versions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_matrix_versions ON matrix_versions
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE matrix_level_labels ENABLE ROW LEVEL SECURITY;
ALTER TABLE matrix_level_labels FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_matrix_level_labels ON matrix_level_labels
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE matrix_cells ENABLE ROW LEVEL SECURITY;
ALTER TABLE matrix_cells FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_matrix_cells ON matrix_cells
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE unit_risk_counters ENABLE ROW LEVEL SECURITY;
ALTER TABLE unit_risk_counters FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_unit_risk_counters ON unit_risk_counters
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risks ENABLE ROW LEVEL SECURITY;
ALTER TABLE risks FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risks ON risks
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_status_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_status_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_status_history ON risk_status_history
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_ownership_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_ownership_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_ownership_history ON risk_ownership_history
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_unit_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_unit_links FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_unit_links ON risk_unit_links
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE assessment_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE assessment_drafts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_assessment_drafts ON assessment_drafts
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_assessments FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_assessments ON risk_assessments
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE risk_assessment_values ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_assessment_values FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_risk_assessment_values ON risk_assessment_values
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE mitigating_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE mitigating_actions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_mitigating_actions ON mitigating_actions
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE action_unit_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE action_unit_links FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_action_unit_links ON action_unit_links
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE mitigating_action_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE mitigating_action_history FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_mitigating_action_history ON mitigating_action_history
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE assessment_target_actions ENABLE ROW LEVEL SECURITY;
ALTER TABLE assessment_target_actions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_assessment_target_actions ON assessment_target_actions
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE follow_up_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE follow_up_entries FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_follow_up_entries ON follow_up_entries
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE document_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_links FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_document_links ON document_links
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE import_batches ENABLE ROW LEVEL SECURITY;
ALTER TABLE import_batches FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_import_batches ON import_batches
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE import_staging_rows ENABLE ROW LEVEL SECURITY;
ALTER TABLE import_staging_rows FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_import_staging_rows ON import_staging_rows
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE import_issues ENABLE ROW LEVEL SECURITY;
ALTER TABLE import_issues FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_import_issues ON import_issues
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE import_catalog_resolutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE import_catalog_resolutions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_import_catalog_resolutions ON import_catalog_resolutions
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE retention_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE retention_policies FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_retention_policies ON retention_policies
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_audit_events ON audit_events
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
ALTER TABLE user_anonymization_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_anonymization_events FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_user_anonymization_events ON user_anonymization_events
 FOR ALL TO PUBLIC
 USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_tenants ON tenants
 FOR ALL TO PUBLIC
 USING (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
 WITH CHECK (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

-- PostgreSQL 15 security_invoker views preserve underlying RLS.
ALTER VIEW v_effective_matrix_versions SET (security_invoker = true);
ALTER VIEW v_current_risk_assessments SET (security_invoker = true);
ALTER VIEW v_current_risk_assessment_values SET (security_invoker = true);
ALTER VIEW v_owned_risk_register SET (security_invoker = true);
ALTER VIEW v_linked_risk_register SET (security_invoker = true);

-- Product template tables are supplier-maintained global reference data.
-- Runtime role must have SELECT-only grants on these tables; never UPDATE/DELETE.
-- Tenant bootstrap is a separately audited, privileged operation and must
-- not use the ordinary risk_app runtime role.
-- DB role grants must be applied by deployment automation after schema creation.
-- Do not use table owner or superuser for API connections.

-- Bootstrap identity resolution before selecting a tenant.
-- SECURITY: only the separately provisioned identity-resolver DB role may EXECUTE.
-- FastAPI MUST verify Entra JWT signature, issuer, audience, tid and oid before calling.
-- Do not expose this function to the normal tenant-scoped runtime DB role.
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
-- SECURITY DEPLOYMENT PREREQUISITE: own this function with a dedicated NOLOGIN
-- role granted BYPASSRLS and SELECT ONLY on users, tenants, tenant_user_roles.
-- ALTER FUNCTION risk_management.resolve_identity_tenants(uuid,uuid) OWNER TO risk_identity_definer;
-- GRANT EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid,uuid) TO risk_identity_resolver;
-- REVOKE EXECUTE from risk_app and PUBLIC. Verify with a real non-superuser test.
-- A SECURITY DEFINER function owned by a regular table owner is NOT enough
-- because FORCE ROW LEVEL SECURITY also applies to table owners.
-- Deployment automation grants EXECUTE ONLY to a dedicated identity-resolver role.
-- This function's owner is a tightly controlled schema owner; audit all calls.

-- ---------------------------------------------------------------------------
-- Documentation and operational grants
-- ---------------------------------------------------------------------------

COMMENT ON SCHEMA risk_management IS
'Risk Management MVP. All tenant-bound API queries must include validated tenant context.';
COMMENT ON TABLE users IS
'One tenant-scoped profile per person per tenant; no cross-tenant profile sharing.';
COMMENT ON TABLE risk_assessments IS
'Immutable saved assessment versions. Current version is the greatest version_no per risk and unit.';
COMMENT ON TABLE risk_assessment_values IS
'Snapshots probability, impact, calculated score and historical zone at save time.';
COMMENT ON VIEW v_current_risk_assessment_values IS
'Exposes historical zone and current zone separately so appetite changes are distinguishable from exposure changes.';
COMMENT ON TABLE audit_events IS
'Append-only technical audit trail. Backend writes audit rows in the same transaction as business changes.';
COMMENT ON TABLE retention_policies IS
'Future-ready retention configuration. MVP creates policies disabled; later releases may enable them without a schema redesign.';

-- Example least-privilege grants for roles created by deployment automation:
-- GRANT EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid,uuid) TO risk_identity_resolver;
-- GRANT USAGE ON SCHEMA risk_management TO risk_app;
-- GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA risk_management TO risk_app;
-- REVOKE UPDATE, DELETE ON audit_events, risk_assessments, risk_assessment_values,
--     risk_status_history, risk_ownership_history, mitigating_action_history,
--     follow_up_entries FROM risk_app;
-- GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA risk_management TO risk_app;
-- Product-template tables should be writable only by the supplier administration role.


-- ---------------------------------------------------------------------------
-- Idempotency persistence for synchronous POST mutations (REV-005 / 5A)
-- ---------------------------------------------------------------------------

CREATE TABLE idempotency_keys (
    tenant_id        uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    idempotency_key  text NOT NULL CHECK (length(idempotency_key) BETWEEN 8 AND 100),
    operation_id     text NOT NULL CHECK (btrim(operation_id) <> ''),
    request_sha256   text NOT NULL CHECK (request_sha256 ~ '^[0-9a-fA-F]{64}$'),
    response_status  integer NOT NULL CHECK (response_status BETWEEN 200 AND 299),
    response_body    jsonb,
    created_at       timestamptz NOT NULL DEFAULT now(),
    expires_at       timestamptz NOT NULL DEFAULT (now() + interval '24 hours'),
    PRIMARY KEY (tenant_id, idempotency_key)
);

CREATE INDEX ix_idempotency_keys_expires
    ON idempotency_keys (expires_at);

ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE idempotency_keys FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope_idempotency_keys ON idempotency_keys
    FOR ALL TO PUBLIC
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);


COMMIT;
