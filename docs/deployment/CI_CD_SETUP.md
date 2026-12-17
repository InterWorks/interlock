# CI/CD Setup Guide

How InterLock is deployed to Snowflake (SPCS) from GitHub Actions, with separate dev and prod environments. The workflow is [.github/workflows/deploy.yml](../../.github/workflows/deploy.yml); the deploy logic is [deploy-app-package.py](../../deploy-app-package.py). For a one-page summary see [CI_CD_QUICK_REFERENCE.md](CI_CD_QUICK_REFERENCE.md).

> Snowflake is the only deployment target today. Other platforms (e.g. Databricks) will need their own deploy path; see [ADDING_A_DATABASE_PROVIDER.md](../getting-started/ADDING_A_DATABASE_PROVIDER.md).

## Setup checklist

One-time setup, in order. Steps 1 to 3 are in Snowflake and GitHub; once done, pushes deploy automatically.

1. **Snowflake:** run [SNOWFLAKE_CI_SETUP.sql](SNOWFLAKE_CI_SETUP.sql). Section 1 creates the dev warehouse, role and user; section 2 (commented out) does the same for prod. See [First-time Snowflake setup](#first-time-snowflake-setup).
2. **GitHub environments:** create `development` (branch `dev-layer`) and `production` (branch `main`, required reviewers), and add their secrets. See [GitHub setup](#github-setup).
3. **Branch protection:** protect `dev-layer` and `main`.
4. **Check it:** merge to `dev-layer`, open **Actions → Deploy**, and confirm `deploy_dev` succeeds before promoting to `main`.

Nothing else is required: there are no other environment variables, and `DOCKERFILE_PATH` is an optional repository variable.

## Branching and deployment flow

```
feat/* ──PR──► dev-layer ──PR──► main
                  │                 │
          deploy_dev (auto)   deploy_prod (manual)
                  │                 │
           INTERLOCK_DEV        INTERLOCK
```

| Branch | Job | Trigger | Result |
|---|---|---|---|
| `dev-layer` | `deploy_dev` | Automatic on push | Deploys `INTERLOCK_DEV` |
| `main` | `deploy_prod` | Manual approval (required reviewers on the `production` environment) | Deploys `INTERLOCK` |

Feature branches (`feat/*`) are not deployed by CI. Pull requests target `dev-layer`; once verified in dev, a pull request from `dev-layer` to `main` promotes the change.

## GitHub setup

### 1. Environments and secrets

**Settings → Environments**: create `development` and `production`, and add these as **environment secrets** (they are only exposed to jobs that deploy to that environment):

| Environment | Required secrets | Optional |
|---|---|---|
| `development` | `SNOWFLAKE_ACCOUNT_DEV`, `SNOWFLAKE_USER_DEV`, `SNOWFLAKE_PASSWORD_DEV` | `SNOWFLAKE_ROLE_DEV`, `SNOWFLAKE_WAREHOUSE_DEV` |
| `production` | `SNOWFLAKE_ACCOUNT_PROD`, `SNOWFLAKE_USER_PROD`, `SNOWFLAKE_PASSWORD_PROD` | `SNOWFLAKE_ROLE_PROD`, `SNOWFLAKE_WAREHOUSE_PROD` |

`SNOWFLAKE_ACCOUNT_*` uses the `ORG-ACCOUNT` form (Snowflake → account menu → *Copy account identifier*). Before each deploy, [.github/scripts/write_snowflake_config.py](../../.github/scripts/write_snowflake_config.py) writes these into `~/.snowflake/connections.toml` as the profile `dev-interlock` or `prod-interlock`, which is what `--connection` reads. The password is also used for the registry login.

Optionally set a `DOCKERFILE_PATH` repository variable (**Settings → Secrets and variables → Actions → Variables**); it defaults to `Dockerfile`.

On the `production` environment, enable **Required reviewers** (this is what makes `deploy_prod` wait for manual approval) and restrict deployment branches to `main`. Restrict `development` to `dev-layer`.

### 2. Branch protection

**Settings → Branches** (or **Rules → Rulesets**):
- `dev-layer`: require a pull request, 1+ approval, no direct pushes.
- `main`: require a pull request, 2+ approvals, no direct pushes.

## First-time Snowflake setup

Do this once per Snowflake account before the first CI deploy. It gives CI its own X-Small warehouse (auto-suspends after 60 seconds), role and user per environment instead of your personal login. Dev and prod are completely separate, and everything dev has a `_DEV` suffix:

| | Dev | Prod |
|---|---|---|
| Warehouse | `INTERLOCK_CI_WH_DEV` | `INTERLOCK_CI_WH` |
| CI user | `INTERLOCK_CI_DEV` | `INTERLOCK_CI` |
| Deploy role | `INTERLOCK_DEPLOYER_DEV` | `INTERLOCK_DEPLOYER` |

Run [SNOWFLAKE_CI_SETUP.sql](SNOWFLAKE_CI_SETUP.sql) as `ACCOUNTADMIN` (or a role that can create roles and users), replacing the placeholder passwords first. Section 1 is dev; uncomment section 2 for prod.

> The SQL is a starting point and has not been run against a live account. The deploy script's application-package step is itself unconfirmed (see "Known pipeline gaps"), so the privileges may need adjusting once you see a real deploy run. Keep the password out of the repository.

Then add these as environment secrets (see [GitHub setup](#github-setup)). Use a different password for each environment.

| `development` secret | Value | `production` secret | Value |
|---|---|---|---|
| `SNOWFLAKE_ACCOUNT_DEV` | `ORG-ACCOUNT` identifier | `SNOWFLAKE_ACCOUNT_PROD` | `ORG-ACCOUNT` identifier |
| `SNOWFLAKE_USER_DEV` | `INTERLOCK_CI_DEV` | `SNOWFLAKE_USER_PROD` | `INTERLOCK_CI` |
| `SNOWFLAKE_PASSWORD_DEV` | the dev password | `SNOWFLAKE_PASSWORD_PROD` | the prod password |
| `SNOWFLAKE_ROLE_DEV` | `INTERLOCK_DEPLOYER_DEV` | `SNOWFLAKE_ROLE_PROD` | `INTERLOCK_DEPLOYER` |
| `SNOWFLAKE_WAREHOUSE_DEV` | `INTERLOCK_CI_WH_DEV` | `SNOWFLAKE_WAREHOUSE_PROD` | `INTERLOCK_CI_WH` |

Notes:
- **Dev and prod in one account** is fine while the object names differ (`INTERLOCK_DEV*` against `INTERLOCK*`). For real production, use a separate account (or at least a separate user and role) with its own `_PROD` secrets.
- **Rotate the password** on a schedule and whenever it has been exposed. If your account later requires key-pair auth for service users, the deploy script and `write_snowflake_config.py` will need to support it.
- **Network policy:** if the account uses one, GitHub-hosted runner IPs must be allowed, or CI will be blocked. Alternatively use a self-hosted runner with a fixed IP.
- The script ends with `GRANT APPLICATION ROLE ... TO ROLE ACCOUNTADMIN`; if that fails for the deploy role, adjust the role or the grant rather than running CI as `ACCOUNTADMIN`.

## Connection profiles

| Profile | Purpose |
|---|---|
| `developer-testing` | Local work only (your own account). See [GETTING_STARTED.md](../getting-started/GETTING_STARTED.md#connection-profiles) |
| `dev-interlock` | Written by CI for `deploy_dev` |
| `prod-interlock` | Written by CI for `deploy_prod`, production only |

## How the deploy script reads configuration

`deploy-app-package.py` reads:

| Input | Source | Default |
|---|---|---|
| `--connection` / `SNOWFLAKE_CONNECTION` | Named profile in `~/.snowflake/connections.toml` | `developer-testing` |
| `--environment` / `DEPLOY_ENV` | `dev` or `prod` | `dev` |
| `--dockerfile` / `DOCKERFILE_PATH` | Path to Dockerfile | `Dockerfile` |
| `SNOWFLAKE_PASSWORD` | Environment variable (required) | none |

Account, user, warehouse and role come from the named connection profile, not from individual environment variables.

### Known pipeline gaps

Points 1, 2 and 3 are handled by `.github/workflows/deploy.yml` (it maps `SNOWFLAKE_PASSWORD_DEV`/`_PROD` onto `SNOWFLAKE_PASSWORD`, and GitHub-hosted runners include Docker). The rest should be fixed before relying on the pipeline:

1. **Password variable name (handled).** The script requires `SNOWFLAKE_PASSWORD`; each job sets it from `secrets.SNOWFLAKE_PASSWORD_DEV` / `_PROD`.
2. **Connection profile (handled).** `--connection` expects a profile in `~/.snowflake/connections.toml`; the workflow writes one from the environment secrets before each deploy.
3. **Docker (handled).** The script runs `docker build` and `docker push`; `ubuntu-latest` runners include Docker.
4. **Application package (rewritten, unverified).** The script now creates a real application package and stage, uploads `app/manifest.yml`, `setup_script.sql`, `service_spec.yml` and `app/README.md`, and installs the app from the stage. It has not been run against a live account yet, so expect the first deploy to need a fix or two. See [SPCS_DEPLOYMENT_GUIDE.md](SPCS_DEPLOYMENT_GUIDE.md#what-happens-on-deploy).

## Environments

| Environment | App | Application package | Image database | Image repository |
|---|---|---|---|---|
| dev | `INTERLOCK_DEV` | `INTERLOCK_DEV_PKG` | `INTERLOCK_DEV_IMG` | `interlock_dev_images` |
| prod | `INTERLOCK` | `INTERLOCK_PKG` | `INTERLOCK_IMG` | `interlock_images` |

## Developer workflow

```bash
git checkout dev-layer && git pull origin dev-layer
git checkout -b feat/my-feature
# ...work, commit...
git push origin feat/my-feature      # open a pull request targeting dev-layer
```

After merge to `dev-layer`, `deploy_dev` runs; test in `INTERLOCK_DEV`. Then open a pull request `dev-layer` → `main`, and after merge approve the `deploy_prod` run in **Actions**.

To deploy from your own machine instead of CI, see [SPCS_QUICKSTART.md](SPCS_QUICKSTART.md).

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `SNOWFLAKE_PASSWORD environment variable not set` | The secret is missing from the `development`/`production` environment, or the job isn't using that environment |
| Connection / profile errors | A required `SNOWFLAKE_ACCOUNT_*` / `_USER_*` / `_PASSWORD_*` secret is missing or wrong (the config step lists missing ones) |
| `docker: command not found` | Only on self-hosted runners without Docker |
| Registry authentication denied | Wrong password, or wrong account/user in the connection profile |
| Dev job doesn't run | You didn't merge to `dev-layer`; the workflow only runs on pushes to `dev-layer` |
| Prod job stuck | By design: waiting for required-reviewer approval on the `production` environment |
| Secrets missing in job | Secret was added at repository level but the job reads it from an environment, or the branch isn't allowed to deploy to that environment |

## Security checklist

- [ ] Secrets are environment-scoped, with deployment branches restricted
- [ ] `.env` files and passwords are never committed
- [ ] Separate credentials for dev and prod
- [ ] Credentials rotated regularly
- [ ] `main` requires 2 approvals; `deploy_prod` keeps required reviewers
