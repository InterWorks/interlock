# InterLock SPCS Deployment Guide

How InterLock is deployed to Snowflake as a container-based Native App using Snowpark Container Services (SPCS). For the short version see [SPCS_QUICKSTART.md](SPCS_QUICKSTART.md); for pipeline deploys see [CI_CD_SETUP.md](CI_CD_SETUP.md).

> Snowflake is the only supported deployment target today. Databricks and other platforms are planned and will need their own deployment path ([ADDING_A_DATABASE_PROVIDER.md](../getting-started/ADDING_A_DATABASE_PROVIDER.md)).

## Prerequisites

- Docker (20.10+) installed and running
- Python 3.11+ with `snowflake-connector-python` (installed via `snowflake-snowpark-python` in `requirements.txt`)
- A named connection profile in `~/.snowflake/connections.toml`:

  ```toml
  [developer-testing]
  account = "xy12345.us-east-1"
  user = "your_username"
  password = "your_password"
  warehouse = "COMPUTE_WH"
  role = "ACCOUNTADMIN"
  ```
- A role that can create databases and image repositories, in a region where SPCS image repositories are available

## What happens on deploy

A container Native App has three parts: the image, the app files and the application. The deploy builds each in turn.

```
Your machine / CI                    Snowflake account (provider)
─────────────────                    ────────────────────────────
docker build  ──►  interlock image
docker push   ───────────────────►  <IMG_DB>.IMAGES.<repo>      (image repository)
render + PUT  ───────────────────►  <PKG>.INTERLOCK_APP_SRC.STAGE
 manifest.yml, README.md,            (inside application package <PKG>)
 setup_script.sql, service/service_spec.yml
                                     CREATE APPLICATION <APP>
                                     FROM APPLICATION PACKAGE <PKG>
                                     USING '@<PKG>.INTERLOCK_APP_SRC.STAGE'
```

`python deploy-app-package.py --connection developer-testing --environment dev` (what CI runs, with `dev-interlock`/`dev` or `prod-interlock`/`prod`) performs, in order:

1. Create the image database, the `IMAGES` schema and the image repository, and look up the repository URL.
2. Create the application package, the `INTERLOCK_APP_SRC` schema and a `STAGE` inside it.
3. Log Docker in to the Snowflake registry as the current user, using `SNOWFLAKE_PASSWORD`. The registry host comes from the image repository URL (`<org>-<account>.registry.snowflakecomputing.com`).
4. Build the image (always `linux/amd64`, which is what Snowflake runs, even on an Apple-silicon Mac) and push it.
5. Fill the image path into `app/manifest.yml` and `service_spec.yml`, then upload them with `app/README.md` and `setup_script.sql` to the stage.
6. Drop and recreate the application from the staged files, and grant `INTERLOCK_APP_PUBLIC` to ACCOUNTADMIN.

| | dev | prod |
|---|---|---|
| Application package | `INTERLOCK_DEV_PKG` | `INTERLOCK_PKG` |
| Image database | `INTERLOCK_DEV_IMG` | `INTERLOCK_IMG` |
| Image repository | `interlock_dev_images` | `interlock_images` |
| Application | `INTERLOCK_DEV` | `INTERLOCK` |

The image path differs between environments because it contains the image database name, which is why `app/manifest.yml` and `service_spec.yml` are templates. Each holds an `__IMAGE_PATH__` placeholder.

Options: `--connection` (`SNOWFLAKE_CONNECTION`, default `developer-testing`), `--environment` (`DEPLOY_ENV`, default `dev`), `--dockerfile` (`DOCKERFILE_PATH`, default `Dockerfile`). `SNOWFLAKE_PASSWORD` must be set.

An application installed straight from staged files cannot be upgraded in place, so each deploy drops and recreates it. That is fine for dev. Versioned upgrades for prod are a later step (see [DISTRIBUTION_OPTIONS.md](DISTRIBUTION_OPTIONS.md)).

> **If an earlier deploy created `INTERLOCK_DEV_PKG` or `INTERLOCK_PKG` as a plain database,** the new deploy cannot create an application package with that name. Drop the old database first (`DROP DATABASE INTERLOCK_DEV_PKG;`). The old deploy never produced a working app, so nothing is lost.

**Not yet verified:** none of this has run against a live account. The statements follow Snowflake's container Native App documentation, but the package's access to the image (Snowflake does not let you grant an outside database to the package, so the deploying role reads it directly), the `default_web_endpoint` entry and the `PUT` upload are the most likely places for a first deploy to fail. Send the error from the deploy log if it does.

## The container image

The [Dockerfile](../../Dockerfile) is a multi-stage build. Stage 1 (`node:20-slim`) builds the React frontend with `VITE_API_URL=""` so the app calls the API on the same origin. Stage 2 (`python:3.11-slim`) installs `requirements.txt`, copies the repository and the built frontend, and runs `uvicorn src.api.main:app` on port 8000, with a health check on `/health`.

**Serving:** FastAPI serves both `/api/...` and the built React app (with an `index.html` fallback for client-side routes). **Not yet validated:** the SPCS service specification ([service_spec.yml](../../service_spec.yml)) and the `app_public.start_app` procedure in `setup_script.sql` were written from Snowflake's documented pattern and have not been run against a live account. The previous `CREATE STREAMLIT` object has been removed from `setup_script.sql`, so the app has no UI in Snowflake until the service route is verified.

## Testing the image locally

```bash
docker build -t interlock_images:latest .
docker run -p 8000:8000 \
  -e SNOWFLAKE_ACCOUNT=... -e SNOWFLAKE_USER=... -e SNOWFLAKE_PASSWORD=... \
  -e SNOWFLAKE_WAREHOUSE=... -e SNOWFLAKE_ROLE=... \
  interlock_images:latest
```

Outside Snowflake the app's client reads the `SNOWFLAKE_*` variables (account, user, password, warehouse, database, schema, role). Inside the Native App it uses the active Snowflake session instead.

## After deploying

The app starts itself. The manifest uses `manifest_version: 2`, so Snowflake grants the compute pool, warehouse and service endpoint privileges when the app is installed. The setup script then runs `app_public.start_app()`, which creates the compute pool `<APP>_COMPUTE_POOL` and the warehouse `<APP>_WH` and starts the service. Open the app from **Data Products → Apps** in Snowsight once it is ready.

If the service did not start, call the procedure yourself. It reports the reason if it cannot:

```sql
CALL INTERLOCK_DEV.app_public.start_app();
SELECT SYSTEM$GET_SERVICE_STATUS('INTERLOCK_DEV.interlock_core.interlock_service');
SHOW ENDPOINTS IN SERVICE INTERLOCK_DEV.interlock_core.interlock_service;
```

If it says a privilege is missing, an app installed from staged files in your own account may not have been auto-granted. Grant by hand, then call it again:

```sql
GRANT CREATE COMPUTE POOL ON ACCOUNT TO APPLICATION INTERLOCK_DEV;
GRANT CREATE WAREHOUSE ON ACCOUNT TO APPLICATION INTERLOCK_DEV;
GRANT BIND SERVICE ENDPOINT ON ACCOUNT TO APPLICATION INTERLOCK_DEV;
CALL INTERLOCK_DEV.app_public.start_app();
```

**Role hierarchy.** The RBAC role tree reads `SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_ROLES`, so the manifest requests the `SECURITY_VIEWER` role from the `SNOWFLAKE` database. Snowflake does not grant it automatically. As `ACCOUNTADMIN`, open the app in Snowsight, go to **Permissions → Role grants for SNOWFLAKE database** and switch `SECURITY_VIEWER` on. Or run:

```sql
GRANT DATABASE ROLE SNOWFLAKE.SECURITY_VIEWER TO APPLICATION INTERLOCK_DEV;
```

The deploy tries this grant for our own install, but a CI role usually cannot, so expect a warning there. `SECURITY_VIEWER` covers security metadata (roles, users, grants), not usage or cost data. Without it every role appears on one row with no parents. ACCOUNT_USAGE can lag by up to a few hours.



```sql
SHOW APPLICATIONS LIKE 'INTERLOCK%';
GRANT APPLICATION ROLE INTERLOCK.INTERLOCK_APP_PUBLIC TO ROLE analyst_role;  -- optional
```

Open the app from **Data Products → Apps** in Snowsight. To distribute beyond your account, create a private listing from the application package in the Snowflake UI.

## Troubleshooting

| Problem | Fix |
|---|---|
| Docker not found | Install Docker Desktop and restart the terminal |
| `SNOWFLAKE_PASSWORD environment variable not set` | `export SNOWFLAKE_PASSWORD=...` |
| Registry authentication failed | Check the password and the profile's account and user |
| Docker build failed | Run `docker build --progress=plain -t interlock_images:latest .` and check `requirements.txt` |
| Image push timeout | Retry (first push is slow); check `docker system df` for disk space |
| Port 8000 in use locally | `docker run -p 8001:8000 interlock_images:latest` |
| App won't start | Check the service logs in Snowsight for the application |

## References

- [Snowflake Native Apps](https://docs.snowflake.com/en/developer-guide/native-apps/overview)
- [Native Apps with SPCS](https://docs.snowflake.com/en/developer-guide/native-apps/native-apps-spcs)
