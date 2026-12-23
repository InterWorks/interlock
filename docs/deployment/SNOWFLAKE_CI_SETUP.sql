-- One-time Snowflake setup for CI deploys (see CI_CD_SETUP.md, "First-time Snowflake setup").
--
-- Run as ACCOUNTADMIN (or a role that can create warehouses, roles and users).
-- NOT a replacement for setup_script.sql, which is the Native App install
-- script that runs in the customer's account.
--
-- Dev and prod are completely separate; everything dev has a _DEV suffix:
--
--                   dev                      prod
--   warehouse       INTERLOCK_CI_WH_DEV      INTERLOCK_CI_WH
--   deploy role     INTERLOCK_DEPLOYER_DEV   INTERLOCK_DEPLOYER
--   CI user         INTERLOCK_CI_DEV         INTERLOCK_CI
--
-- Run section 1 (dev) now. Run section 2 (prod) only when you set up
-- production, in the same account or in a separate prod account.
--
-- This has not been run against a live account: the deploy script's
-- application-package step is unconfirmed, so privileges may need adjusting
-- once you see a real deploy run.
--
-- Before running: replace each <generate-a-long-random-password> with a
-- different long random value. Never commit real passwords; store them only in
-- the GitHub environment secrets.

USE ROLE ACCOUNTADMIN;

-- =============================================================================
-- 1. Dev: used by the `development` GitHub environment
-- =============================================================================
CREATE WAREHOUSE IF NOT EXISTS INTERLOCK_CI_WH_DEV
  WAREHOUSE_SIZE = XSMALL
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;

CREATE ROLE IF NOT EXISTS INTERLOCK_DEPLOYER_DEV;
GRANT CREATE DATABASE ON ACCOUNT TO ROLE INTERLOCK_DEPLOYER_DEV;
GRANT CREATE APPLICATION PACKAGE ON ACCOUNT TO ROLE INTERLOCK_DEPLOYER_DEV;
GRANT CREATE APPLICATION ON ACCOUNT TO ROLE INTERLOCK_DEPLOYER_DEV;
GRANT USAGE ON WAREHOUSE INTERLOCK_CI_WH_DEV TO ROLE INTERLOCK_DEPLOYER_DEV;
-- The app reads role grants for the hierarchy view, and Snowflake never grants that one
-- automatically (the manifest's other privileges are granted at install). This lets the deploy
-- grant it to our own install. If this line errors, skip it and run
-- `GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE TO APPLICATION <app>;` as ACCOUNTADMIN.
GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE TO ROLE INTERLOCK_DEPLOYER_DEV WITH GRANT OPTION;

-- LEGACY_SERVICE allows password auth without MFA, which is what the deploy
-- script and registry login use today.
CREATE USER IF NOT EXISTS INTERLOCK_CI_DEV
  TYPE = LEGACY_SERVICE
  PASSWORD = '<generate-a-long-random-password>'
  DEFAULT_ROLE = INTERLOCK_DEPLOYER_DEV
  DEFAULT_WAREHOUSE = INTERLOCK_CI_WH_DEV;
GRANT ROLE INTERLOCK_DEPLOYER_DEV TO USER INTERLOCK_CI_DEV;

-- =============================================================================
-- 2. Prod: used by the `production` GitHub environment
--    (run only when you are ready to set up production)
-- =============================================================================
CREATE WAREHOUSE IF NOT EXISTS INTERLOCK_CI_WH
  WAREHOUSE_SIZE = XSMALL
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;

CREATE ROLE IF NOT EXISTS INTERLOCK_DEPLOYER;
GRANT CREATE DATABASE ON ACCOUNT TO ROLE INTERLOCK_DEPLOYER;
GRANT CREATE APPLICATION PACKAGE ON ACCOUNT TO ROLE INTERLOCK_DEPLOYER;
GRANT CREATE APPLICATION ON ACCOUNT TO ROLE INTERLOCK_DEPLOYER;
GRANT USAGE ON WAREHOUSE INTERLOCK_CI_WH TO ROLE INTERLOCK_DEPLOYER;
-- The app reads role grants for the hierarchy view, and Snowflake never grants that one
-- automatically (the manifest's other privileges are granted at install). This lets the deploy
-- grant it to our own install. If this line errors, skip it and run
-- `GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE TO APPLICATION <app>;` as ACCOUNTADMIN.
GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE TO ROLE INTERLOCK_DEPLOYER WITH GRANT OPTION;

CREATE USER IF NOT EXISTS INTERLOCK_CI
  TYPE = LEGACY_SERVICE
  PASSWORD = --'<generate-a-long-random-password>'
  DEFAULT_ROLE = INTERLOCK_DEPLOYER
  DEFAULT_WAREHOUSE = INTERLOCK_CI_WH;
GRANT ROLE INTERLOCK_DEPLOYER TO USER INTERLOCK_CI;
