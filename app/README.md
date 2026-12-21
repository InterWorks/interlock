# InterLock

InterLock is a governance control plane for your Snowflake account: role-based access control, row and column security, segregation of duties, health checks and audit logging.

## Getting started

1. Grant the app the privileges it requests when Snowsight asks (create a compute pool, create a warehouse and bind a service endpoint). The app then creates its compute pool and starts its service on its own.
2. Open the app from **Data Products → Apps** in Snowsight once activation finishes.
3. Complete the Setup Wizard on the Home page.

If you grant the privileges with SQL instead, Snowsight does not run the startup step. Call it yourself: `CALL <app_name>.app_public.grant_callback(ARRAY_CONSTRUCT('CREATE COMPUTE POOL', 'CREATE WAREHOUSE', 'BIND SERVICE ENDPOINT'));`

Grant the `INTERLOCK_APP_PUBLIC` application role to anyone who should use the app.
