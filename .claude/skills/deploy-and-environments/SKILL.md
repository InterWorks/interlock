---
name: deploy-and-environments
description: Reference for how InterLock is built, deployed (Snowflake SPCS Native App via GitHub Actions), and run locally, including environments, files involved, and what each change type requires. Use for questions about deployment, CI/CD, environments, Docker/SPCS, or when a change touches deploy-app-package.py, Dockerfile, service_spec.yml, setup_script.sql, or .github/workflows/deploy.yml. Read-only guidance; never deploys.
---

# Deploy & environments (reference, not an action)

Never run `deploy-app-package.py`, push images, or trigger pipelines from this skill. Deploys happen via CI on merge; a manual run is the user's decision and needs their Snowflake credentials.

## Environments and flow

| Branch | Workflow job | Trigger | Snowflake app / package |
|---|---|---|---|
| `dev-layer` | `deploy_dev` | automatic on merge | `INTERLOCK_DEV` / `INTERLOCK_DEV_PKG` |
| `main` | `deploy_prod` | **manual approval** (required reviewers on the `production` environment) after merge | `INTERLOCK` / `INTERLOCK_PKG` |

Feature branches (`feat/*`, `fix/*`) deploy nothing; PR into `dev-layer`, verify in Dev, then PR `dev-layer` → `main`. See `/branch-and-pr`.

CI secrets (GitHub → Settings → Environments → `development` / `production`): `SNOWFLAKE_ACCOUNT_*`, `SNOWFLAKE_USER_*`, `SNOWFLAKE_PASSWORD_*` (+ optional `_ROLE_*`, `_WAREHOUSE_*`) for DEV/PROD, written to a `dev-interlock`/`prod-interlock` profile by `.github/scripts/write_snowflake_config.py`; optional `DOCKERFILE_PATH` repository variable.

## Files and what they do

| File | Role | Change it when |
|---|---|---|
| `.github/workflows/deploy.yml` | two deploy jobs on `ubuntu-latest`, Python 3.11, installs `snowflake-connector-python`, runs `deploy-app-package.py --connection … --environment dev|prod --dockerfile …` | adding stages/checks; there is currently **no test/lint job** |
| `deploy-app-package.py` | builds the Docker image, pushes it to the Snowflake image repo, creates the image repo and application package, uploads the app files (`app/manifest.yml`, `app/README.md`, `setup_script.sql`, `service_spec.yml`, the last two rendered with the env's image path) to the package stage, and installs the app from it. Args: `--connection` (profile in `~/.snowflake/connections.toml`), `--environment dev|prod`, `--dockerfile`. Hyphenated filename is an established CI contract: don't rename | deploy mechanics change |
| `Dockerfile` | two stages: `node:20-slim` builds the React app (`VITE_API_URL=""`, same-origin), then `python:3.11-slim` runs FastAPI serving both SPA and `/api` on port 8000. Commit history says it has not been verified end to end | new runtime deps / build steps |
| `service_spec.yml` | SPCS service spec (container, image path, readiness probe on :8000); marked **untested against a live account**; the image path must match what the deploy script pushes (dev uses `INTERLOCK_DEV_PKG` / `interlock_dev_images`) | ports, env, resources, image path |
| `setup_script.sql` | runs automatically on customer install: app roles, `interlock_core` schema, service creation | new grants/privileges the app needs, new app-level objects |
| `development/DEVELOPMENT_OBJECTS_SF.sql` | dev-only Snowflake objects | local/dev environment setup |
| `requirements.txt` / `frontend/package.json` | dependencies baked into the image | adding a dependency (also mention in the PR) |

Control tables are **not** created by `setup_script.sql`; the Setup Wizard renders them from `src/infrastructure/persistence/control_schema_spec.py`. A new table needs a `TableSpec` there, not hand-written DDL.

## Change type → what else to check

- New backend dependency → `requirements.txt` (and that it installs on Python 3.11, which CI targets).
- New env var → `README.md` Environment Variables table, `service_spec.yml` if the container needs it, `docs/deployment/*`.
- New Snowflake privilege/object needed at runtime → `setup_script.sql` (and the privileges the Native App requests); flag clearly in the PR since it affects customer installs.
- Provider-specific behaviour → `src/infrastructure/databases/<provider>/`; never in domain/API code.
- Port/path/health changes → `Dockerfile`, `service_spec.yml` readiness probe, `src/api/main.py` (SPA serving).

## Local run

```bash
pip install -r requirements.txt
export SNOWFLAKE_CONNECTION=developer-testing   # or SNOWFLAKE_ACCOUNT/USER/PASSWORD/…
python -m src.api.main                     # http://localhost:8000, API docs at /docs
cd frontend && npm install && npm run dev  # Vite dev server, proxies /api → :8000
```

`DATABASE_PROVIDER` selects the provider (default `snowflake`). Control-schema location can be overridden with the env vars in `src/infrastructure/persistence/control_schema.py`.

## Docs to open only if needed

`docs/deployment/CI_CD_QUICK_REFERENCE.md` (one page), `CI_CD_SETUP.md` (full + known pipeline gaps), `SPCS_DEPLOYMENT_GUIDE.md`, `SPCS_QUICKSTART.md`, `docs/getting-started/LOCAL_SETUP.md`.
