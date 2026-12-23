# InterLock

InterLock is a governance control plane for your Snowflake account: role-based access control, row and column security, segregation of duties, health checks and audit logging.

## Getting started

1. Install the app. It asks for permission to create a compute pool and a warehouse and to expose a web endpoint. Snowflake grants these when you install, and the app then starts its own service. There is nothing to click.
2. Open the app from **Data Products → Apps** in Snowsight.
3. Complete the Setup Wizard on the Home page.

If the app does not open, check that the service started: `CALL <app_name>.app_public.start_app();` starts it and returns the reason if it cannot.

To draw the role hierarchy, the app reads `SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_ROLES`. Open the app in Snowsight, go to **Permissions → Role grants for SNOWFLAKE database**, and switch on `SECURITY_VIEWER` (or run `GRANT DATABASE ROLE SNOWFLAKE.SECURITY_VIEWER TO APPLICATION <app_name>;` as `ACCOUNTADMIN`). It covers security metadata only, not usage or cost data. Without it the RBAC role tree shows every role on one row. ACCOUNT_USAGE can lag by up to a few hours, so new roles and grants appear late.

Grant the `INTERLOCK_APP_PUBLIC` application role to anyone who should use the app.
