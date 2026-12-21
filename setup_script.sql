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

    -- The container's session has no warehouse by default, and INSERT/UPDATE need one.
    -- The app owns a small one and sets it as the service's query warehouse.
    LET wh_name := (SELECT CURRENT_DATABASE()) || '_WH';

    IF (ARRAY_CONTAINS('CREATE WAREHOUSE'::VARIANT, :privileges)) THEN
        CREATE WAREHOUSE IF NOT EXISTS IDENTIFIER(:wh_name)
            WAREHOUSE_SIZE = XSMALL
            AUTO_SUSPEND = 60
            AUTO_RESUME = TRUE
            INITIALLY_SUSPENDED = TRUE;
    END IF;

    IF (ARRAY_CONTAINS('BIND SERVICE ENDPOINT'::VARIANT, :privileges)) THEN
        -- The spec is a template: control_db tells the container to keep its control
        -- tables in this app's own database (interlock_core), not a separate INTERLOCK_DB.
        -- Snowflake only accepts alphanumeric or JSON values, so the name is a JSON string.
        LET app_db := (SELECT CURRENT_DATABASE());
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
    LET wh_name := app_db || '_WH';
    CREATE WAREHOUSE IF NOT EXISTS IDENTIFIER(:wh_name)
        WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE;
    EXECUTE IMMEDIATE 'CREATE SERVICE IF NOT EXISTS interlock_core.interlock_service '
        || 'IN COMPUTE POOL IDENTIFIER(''' || :pool_name || ''') '
        || 'QUERY_WAREHOUSE = IDENTIFIER(''' || :wh_name || ''') '
        || 'FROM SPECIFICATION_TEMPLATE_FILE = ''service/service_spec.yml'' '
        || 'USING (control_db => ''"' || :app_db || '"'')';
    GRANT SERVICE ROLE interlock_core.interlock_service!all_endpoints_usage
        TO APPLICATION ROLE interlock_app_public;
    GRANT MONITOR ON SERVICE interlock_core.interlock_service
        TO APPLICATION ROLE interlock_app_public;
    RETURN 'InterLock service started';
END;
$$;

GRANT USAGE ON PROCEDURE interlock_core.start_service(STRING)
  TO APPLICATION ROLE interlock_app_public;
