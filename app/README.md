# InterLock

InterLock is a governance control plane for your Snowflake account: role-based access control, row and column security, segregation of duties, health checks and audit logging.

## Getting started

1. Grant the app the privileges it requests (create a compute pool and bind a service endpoint).
2. Start the service: `CALL <app_name>.interlock_core.start_service('<compute_pool>');`
3. Open the app from **Data Products → Apps** in Snowsight.
4. Complete the Setup Wizard on the Home page.

Grant the `INTERLOCK_APP_PUBLIC` application role to anyone who should use the app.
