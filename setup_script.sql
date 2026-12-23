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
-- 3. CONTROL TABLES
-- ============================================================================
-- Deliberately not created here. The app's Setup Wizard creates every control table
-- in this schema from src/infrastructure/persistence/control_schema_spec.py, so the
-- definitions live in one place. A second hand-written copy here drifted from the spec
-- and made the wizard report missing columns.

-- ============================================================================
-- 8. PRINT SUCCESS MESSAGE
-- ============================================================================
SELECT 'InterLock Native App initialized successfully!' AS message;

-- ============================================================================
-- 9. CONTAINER SERVICE (FastAPI + React), started at install
-- ============================================================================
-- manifest_version 2 grants CREATE COMPUTE POOL, CREATE WAREHOUSE and BIND SERVICE ENDPOINT
-- before this script runs, so the app starts its own service with no consumer steps. Version 2
-- does not call a grant_callback, so this procedure is called directly below. It is idempotent
-- (every statement is IF NOT EXISTS) so installs, retries and upgrades can run it again.
-- UNTESTED against a live Snowflake account.
CREATE OR ALTER VERSIONED SCHEMA app_public;
GRANT USAGE ON SCHEMA app_public TO APPLICATION ROLE interlock_app_public;

CREATE OR REPLACE PROCEDURE app_public.start_app()
RETURNS STRING
LANGUAGE SQL
AS
$$
DECLARE
    app_db STRING DEFAULT (SELECT CURRENT_DATABASE());
    pool_name STRING;
    wh_name STRING;
BEGIN
    -- Pool and warehouse names are account-wide, so prefix them with the app name.
    pool_name := app_db || '_COMPUTE_POOL';
    wh_name := app_db || '_WH';

    CREATE COMPUTE POOL IF NOT EXISTS IDENTIFIER(:pool_name)
        MIN_NODES = 1
        MAX_NODES = 1
        INSTANCE_FAMILY = CPU_X64_XS
        AUTO_RESUME = TRUE
        AUTO_SUSPEND_SECS = 300;

    -- The container's session has no warehouse by default, and INSERT/UPDATE need one.
    CREATE WAREHOUSE IF NOT EXISTS IDENTIFIER(:wh_name)
        WAREHOUSE_SIZE = XSMALL
        AUTO_SUSPEND = 60
        AUTO_RESUME = TRUE
        INITIALLY_SUSPENDED = TRUE;

    -- The spec is a template: control_db tells the container to keep its control tables in
    -- this app's own database (interlock_core). Snowflake only accepts alphanumeric or JSON
    -- values for template arguments, so the name is passed as a JSON string.
    EXECUTE IMMEDIATE 'CREATE SERVICE IF NOT EXISTS interlock_core.interlock_service '
        || 'IN COMPUTE POOL IDENTIFIER(''' || :pool_name || ''') '
        || 'QUERY_WAREHOUSE = IDENTIFIER(''' || :wh_name || ''') '
        || 'FROM SPECIFICATION_TEMPLATE_FILE = ''service/service_spec.yml'' '
        || 'USING (control_db => ''"' || :app_db || '"'')';

    GRANT SERVICE ROLE interlock_core.interlock_service!all_endpoints_usage
        TO APPLICATION ROLE interlock_app_public;
    -- Lets admins read service status and logs (SYSTEM$GET_SERVICE_LOGS).
    GRANT MONITOR ON SERVICE interlock_core.interlock_service
        TO APPLICATION ROLE interlock_app_public;

    RETURN 'InterLock service started';
EXCEPTION
    WHEN OTHER THEN
        -- Report instead of failing the install, so the cause can be read and the
        -- procedure re-run: CALL <app>.app_public.start_app();
        RETURN 'InterLock service NOT started: ' || SQLERRM;
END;
$$;

GRANT USAGE ON PROCEDURE app_public.start_app()
  TO APPLICATION ROLE interlock_app_public;

CALL app_public.start_app();
