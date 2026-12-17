# SPCS Deployment Quick Start

Deploy InterLock to Snowflake as a container (SPCS) Native App from your machine. Background and troubleshooting: [SPCS_DEPLOYMENT_GUIDE.md](SPCS_DEPLOYMENT_GUIDE.md). Automated deploys: [CI_CD_SETUP.md](CI_CD_SETUP.md).

## Pre-flight

- [ ] Docker running: `docker ps`
- [ ] A named profile in `~/.snowflake/connections.toml` (account, user, warehouse, role)
- [ ] A role that can create databases and image repositories (ACCOUNTADMIN in the examples)
- [ ] Network access to the Snowflake registry (port 443)

## 1. Test the image locally (optional)

```bash
docker build -t interlock_images:latest .
docker run -p 8000:8000 \
  -e SNOWFLAKE_ACCOUNT=... -e SNOWFLAKE_USER=... -e SNOWFLAKE_PASSWORD=... \
  -e SNOWFLAKE_WAREHOUSE=... -e SNOWFLAKE_ROLE=... \
  interlock_images:latest
# http://localhost:8000
```

The app's Snowflake client reads these `SNOWFLAKE_*` variables when it is not running inside Snowflake.

## 2. Deploy

```bash
export SNOWFLAKE_PASSWORD="..."        # required, used for registry login
python deploy-app-package.py --connection developer-testing --environment dev
```

This is for testing the deploy from your machine. `--environment dev` updates the same `INTERLOCK_DEV` app that CI deploys to, so tell the team first. Dev deploys normally happen automatically on merge to `dev-layer`, and production deploys only through CI: see [CI_CD_SETUP.md](CI_CD_SETUP.md).

The script creates the image repository and the application package, logs Docker in to the Snowflake registry, builds and pushes the image, uploads the app files to the package stage, then recreates the application and grants its app role to ACCOUNTADMIN. Details: [SPCS_DEPLOYMENT_GUIDE.md](SPCS_DEPLOYMENT_GUIDE.md#what-happens-on-deploy).

| Setting | Flag / variable | Default |
|---|---|---|
| Connection profile | `--connection` / `SNOWFLAKE_CONNECTION` | `developer-testing` |
| Environment | `--environment` / `DEPLOY_ENV` | `dev` |
| Dockerfile | `--dockerfile` / `DOCKERFILE_PATH` | `Dockerfile` |

## What gets created

| Object | dev | prod |
|---|---|---|
| Application package | `INTERLOCK_DEV_PKG` | `INTERLOCK_PKG` |
| Stage | `INTERLOCK_DEV_PKG.INTERLOCK_APP_SRC.STAGE` | `INTERLOCK_PKG.INTERLOCK_APP_SRC.STAGE` |
| Image database / schema | `INTERLOCK_DEV_IMG.IMAGES` | `INTERLOCK_IMG.IMAGES` |
| Image repository | `interlock_dev_images` | `interlock_images` |
| Application | `INTERLOCK_DEV` | `INTERLOCK` |

## The current image

The `Dockerfile` is a multi-stage build: Node builds the React frontend, then a Python image runs the FastAPI server (`uvicorn src.api.main:app`) on port 8000, which also serves the built React app. The health check is `GET /health`.

The Native App manifest ([app/manifest.yml](../../app/manifest.yml)), the SPCS service specification ([service_spec.yml](../../service_spec.yml)) and the `start_service` procedure in `setup_script.sql` have **not** been validated against a live Snowflake account. The image path in both files is filled in by the deploy script.

## Troubleshooting

| Issue | Fix |
|---|---|
| `docker: command not found` | Install Docker and restart your terminal |
| Registry authentication failed | Check `SNOWFLAKE_PASSWORD` and the profile's account/user |
| Docker build failed | Check `requirements.txt`; use `docker build --progress=plain` |
| Image push timeout | Retry; the first push is slow |
| Port 8000 in use | `docker run -p 8001:8000 ...` |
