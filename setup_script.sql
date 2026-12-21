-- InterLock Native App Setup Script
-- This runs automatically when a client installs the app
-- No manual SQL execution needed

-- ============================================================================
-- 1. CREATE APPLICATION ROLES
-- ============================================================================
CREATE APPLICATION ROLE IF NOT EXISTS interlock_app_public;

-- ============================================================================
-- 2. CREATE INTERNAL SCHEMA FOR APP STATE
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS interlock_core;
-- The app role needs USAGE on the schema, or it cannot call the procedures inside it.
GRANT USAGE ON SCHEMA interlock_core TO APPLICATION ROLE interlock_app_public;

-- ============================================================================
-- 2b. CREATE REGISTRATION CALLBACK PROCEDURE
-- ============================================================================
-- This procedure is triggered when clients bind references (grant permissions)
-- It enables the native Snowflake UI permission wizard instead of manual SQL
CREATE OR REPLACE PROCEDURE interlock_core.register_reference(
    ref_name STRING,
    operation STRING,
    ref_or_alias STRING
)
RETURNS STRING
LANGUAGE SQL
AS
$$
BEGIN
    -- System function that binds/removes consumer's object to app placeholder
    SELECT SYSTEM$SYSTEM_REGISTRATION_REFERENCE(:ref_name, :operation, :ref_or_alias);
    RETURN 'Reference ' || operation || ' successful: ' || ref_name;
END;
$$;

-- Grant interlock_app_public role permission to execute the registration callback
GRANT USAGE ON PROCEDURE interlock_core.register_reference(STRING, STRING, STRING)
  TO APPLICATION ROLE interlock_app_public;

-- ============================================================================
-- 3. CREATE CONTROL LAYER TABLES (Same as standalone version)
-- ============================================================================

-- RBAC_ROLE_DEFINITIONS: Central registry of all managed roles
CREATE TABLE IF NOT EXISTS interlock_core.rbac_role_definitions (
    role_id VARCHAR PRIMARY KEY,
    role_name VARCHAR NOT NULL UNIQUE,
    role_type VARCHAR NOT NULL,
    role_scope VARCHAR NOT NULL,
    parent_role VARCHAR,
    business_owner VARCHAR,
    is_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- RBAC_ROLE_BINDINGS: User-to-role assignments with expiration
CREATE TABLE IF NOT EXISTS interlock_core.rbac_role_bindings (
    binding_id VARCHAR PRIMARY KEY,
    role_id VARCHAR NOT NULL,
    user_name VARCHAR NOT NULL,
    binding_reason VARCHAR,
    binding_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expiration_date TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (role_id) REFERENCES interlock_core.rbac_role_definitions(role_id)
);

-- RLS_POLICY_DEFINITIONS: Row-level security policies
CREATE TABLE IF NOT EXISTS interlock_core.rls_policy_definitions (
    policy_id VARCHAR PRIMARY KEY,
    policy_name VARCHAR NOT NULL,
    database_name VARCHAR NOT NULL,
    schema_name VARCHAR NOT NULL,
    table_name VARCHAR NOT NULL,
    filter_column VARCHAR NOT NULL,
    filter_expression VARCHAR NOT NULL,
    is_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- SOD_CONFLICT_RULES: Segregation of duties conflict definitions
CREATE TABLE IF NOT EXISTS interlock_core.sod_conflict_rules (
    rule_id VARCHAR PRIMARY KEY,
    role_1 VARCHAR NOT NULL,
    role_2 VARCHAR NOT NULL,
    severity VARCHAR NOT NULL,
    description VARCHAR,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- SOD_EXCEPTIONS: SoD exception requests and approvals
CREATE TABLE IF NOT EXISTS interlock_core.sod_exceptions (
    exception_id VARCHAR PRIMARY KEY,
    user_name VARCHAR NOT NULL,
    role_1 VARCHAR NOT NULL,
    role_2 VARCHAR NOT NULL,
    justification VARCHAR NOT NULL,
    business_owner VARCHAR,
    compliance_officer VARCHAR,
    approved_date TIMESTAMP,
    expiration_date TIMESTAMP NOT NULL,
    status VARCHAR DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- GOVERNANCE_AUDIT_LOG: Immutable audit trail of all changes
CREATE TABLE IF NOT EXISTS interlock_core.governance_audit_log (
    log_id VARCHAR PRIMARY KEY,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    action VARCHAR NOT NULL,
    who VARCHAR NOT NULL,
    what VARCHAR NOT NULL,
    before_state VARCHAR,
    after_state VARCHAR,
    status VARCHAR DEFAULT 'SUCCESS',
    error_message VARCHAR
);

-- USER_PROFILES: User lifecycle and attributes
CREATE TABLE IF NOT EXISTS interlock_core.user_profiles (
    user_id VARCHAR PRIMARY KEY,
    email VARCHAR NOT NULL UNIQUE,
    user_type VARCHAR NOT NULL,
    status VARCHAR DEFAULT 'ACTIVE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- CREDENTIALS_VAULT: Encrypted credential storage
CREATE TABLE IF NOT EXISTS interlock_core.credentials_vault (
    credential_id VARCHAR PRIMARY KEY,
    credential_type VARCHAR NOT NULL,
    credential_name VARCHAR NOT NULL,
    encrypted_value VARCHAR NOT NULL,
    expiration_date TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    rotated_at TIMESTAMP
);

-- MONITORING_CONFIGURATION: Configuration settings for monitoring
CREATE TABLE IF NOT EXISTS interlock_core.monitoring_configuration (
    config_id VARCHAR PRIMARY KEY,
    setting_key VARCHAR NOT NULL,
    setting_value VARCHAR NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- SCIM_ACTIVITY: Track identity sync events
CREATE TABLE IF NOT EXISTS interlock_core.scim_activity (
    record_id VARCHAR PRIMARY KEY,
    record_data VARIANT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 4. ADD CONSTRAINTS FOR DATA INTEGRITY
-- ============================================================================
ALTER TABLE interlock_core.rbac_role_bindings
    ADD CONSTRAINT fk_rbac_bindings_role
    FOREIGN KEY (role_id)
    REFERENCES interlock_core.rbac_role_definitions(role_id)
    ENABLE NOVALIDATE;

ALTER TABLE interlock_core.governance_audit_log
    ADD CONSTRAINT check_audit_action_populated
    CHECK (action IS NOT NULL)
    ENABLE NOVALIDATE;

ALTER TABLE interlock_core.sod_exceptions
    ADD CONSTRAINT check_sod_status_enum
    CHECK (status IN ('PENDING', 'ACTIVE', 'EXPIRED', 'REVOKED'))
    ENABLE NOVALIDATE;

-- ============================================================================
-- 5. INTERNAL PERMISSIONS (handled by Snowflake Native App framework)
-- ============================================================================
-- Note: GRANT statements are not needed here as Native App framework
-- manages internal permissions. Permissions are defined in manifest.yml.

-- ============================================================================
-- 6. INITIALIZE CONFIGURATION (Optional)
-- ============================================================================
INSERT INTO interlock_core.monitoring_configuration (config_id, setting_key, setting_value)
VALUES
    ('CONFIG_001', 'app_version', '1.0.0'),
    ('CONFIG_002', 'initialization_date', CURRENT_TIMESTAMP::VARCHAR),
    ('CONFIG_003', 'enable_monitoring', 'true'),
    ('CONFIG_004', 'audit_retention_days', '90');

-- ============================================================================
-- 7. LOG INITIALIZATION
-- ============================================================================
INSERT INTO interlock_core.governance_audit_log (log_id, action, who, what, status)
SELECT
    'INIT_' || UUID_STRING(),
    'INITIALIZE_APP',
    'system',
    'InterLock Native App initialized',
    'SUCCESS';

-- ============================================================================
-- 8. PRINT SUCCESS MESSAGE
-- ============================================================================
SELECT 'InterLock Native App initialized successfully!' AS message;

-- ============================================================================
-- 8b. GRANT CALLBACK (starts the container service when privileges are granted)
-- ============================================================================
-- Snowsight calls this after the consumer grants the privileges in manifest.yml. Without
-- it, an app with a default_web_endpoint cannot activate ("failed to start the service").
-- UNTESTED against a live Snowflake account.
CREATE OR ALTER VERSIONED SCHEMA app_public;
GRANT USAGE ON SCHEMA app_public TO APPLICATION ROLE interlock_app_public;

CREATE OR REPLACE PROCEDURE app_public.grant_callback(privileges ARRAY)
RETURNS STRING
LANGUAGE SQL
AS
$$
BEGIN
    -- Pool names are account-wide, so prefix with the app name.
    LET pool_name := (SELECT CURRENT_DATABASE()) || '_COMPUTE_POOL';

    IF (ARRAY_CONTAINS('CREATE COMPUTE POOL'::VARIANT, :privileges)) THEN
        CREATE COMPUTE POOL IF NOT EXISTS IDENTIFIER(:pool_name)
            MIN_NODES = 1
            MAX_NODES = 1
            INSTANCE_FAMILY = CPU_X64_XS
            AUTO_RESUME = TRUE
            AUTO_SUSPEND_SECS = 300;
    END IF;

    IF (ARRAY_CONTAINS('BIND SERVICE ENDPOINT'::VARIANT, :privileges)) THEN
        -- The spec is a template: control_db tells the container to keep its control
        -- tables in this app's own database (interlock_core), not a separate INTERLOCK_DB.
        -- Snowflake only accepts alphanumeric or JSON values, so the name is a JSON string.
        LET app_db := (SELECT CURRENT_DATABASE());
        EXECUTE IMMEDIATE 'CREATE SERVICE IF NOT EXISTS interlock_core.interlock_service '
            || 'IN COMPUTE POOL IDENTIFIER(''' || :pool_name || ''') '
            || 'FROM SPECIFICATION_TEMPLATE_FILE = ''service/service_spec.yml'' '
            || 'USING (control_db => ''"' || :app_db || '"'')';
        GRANT SERVICE ROLE interlock_core.interlock_service!all_endpoints_usage
            TO APPLICATION ROLE interlock_app_public;
    END IF;

    RETURN 'InterLock service started';
END;
$$;

GRANT USAGE ON PROCEDURE app_public.grant_callback(ARRAY)
  TO APPLICATION ROLE interlock_app_public;

-- ============================================================================
-- 9. CONTAINER SERVICE (FastAPI + React)
-- ============================================================================
-- UNTESTED against a live Snowflake account. The consumer grants CREATE COMPUTE POOL and
-- BIND SERVICE ENDPOINT through the app's privileges (manifest), then calls
-- interlock_core.start_service('<pool>') to start the UI.
CREATE OR REPLACE PROCEDURE interlock_core.start_service(pool_name STRING)
RETURNS STRING
LANGUAGE SQL
AS
$$
BEGIN
    LET app_db := (SELECT CURRENT_DATABASE());
    EXECUTE IMMEDIATE 'CREATE SERVICE IF NOT EXISTS interlock_core.interlock_service '
        || 'IN COMPUTE POOL IDENTIFIER(''' || :pool_name || ''') '
        || 'FROM SPECIFICATION_TEMPLATE_FILE = ''service/service_spec.yml'' '
        || 'USING (control_db => ''"' || :app_db || '"'')';
    GRANT SERVICE ROLE interlock_core.interlock_service!all_endpoints_usage
        TO APPLICATION ROLE interlock_app_public;
    RETURN 'InterLock service started';
END;
$$;

GRANT USAGE ON PROCEDURE interlock_core.start_service(STRING)
  TO APPLICATION ROLE interlock_app_public;
