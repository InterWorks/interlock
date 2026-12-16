# CI/CD Setup Guide

How InterLock is deployed to Snowflake (SPCS) from GitHub Actions, with separate dev and prod environments. The workflow is [.github/workflows/deploy.yml](../../.github/workflows/deploy.yml); the deploy logic is [deploy-app-package.py](../../deploy-app-package.py). For a one-page summary see [CI_CD_QUICK_REFERENCE.md](CI_CD_QUICK_REFERENCE.md).

> Snowflake is the only deployment target today. Other platforms (e.g. Databricks) will need their own deploy path; see [ADDING_A_DATABASE_PROVIDER.md](../getting-started/ADDING_A_DATABASE_PROVIDER.md).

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

| Environment | Secret | Used by |
|---|---|---|
| `development` | `SNOWFLAKE_CONNECTION_DEV` | `deploy_dev` (`--connection`) |
| `development` | `SNOWFLAKE_PASSWORD_DEV` | dev registry login |
| `production` | `SNOWFLAKE_CONNECTION_PROD` | `deploy_prod` (`--connection`) |
| `production` | `SNOWFLAKE_PASSWORD_PROD` | prod registry login |

Optionally set a `DOCKERFILE_PATH` repository variable (**Settings → Secrets and variables → Actions → Variables**); it defaults to `Dockerfile`.

On the `production` environment, enable **Required reviewers** (this is what makes `deploy_prod` wait for manual approval) and restrict deployment branches to `main`. Restrict `development` to `dev-layer`.

### 2. Branch protection

**Settings → Branches** (or **Rules → Rulesets**):
- `dev-layer`: require a pull request, 1+ approval, no direct pushes.
- `main`: require a pull request, 2+ approvals, no direct pushes.

## How the deploy script reads configuration

`deploy-app-package.py` reads:

| Input | Source | Default |
|---|---|---|
| `--connection` / `SNOWFLAKE_CONNECTION` | Named profile in `~/.snowflake/config.toml` | `personal-testing` |
| `--environment` / `DEPLOY_ENV` | `dev` or `prod` | `dev` |
| `--dockerfile` / `DOCKERFILE_PATH` | Path to Dockerfile | `Dockerfile` |
| `SNOWFLAKE_PASSWORD` | Environment variable (required) | none |

Account, user, warehouse and role come from the named connection profile, not from individual environment variables.

### Known pipeline gaps

Points 1 and 3 are handled by `.github/workflows/deploy.yml` (it maps `SNOWFLAKE_PASSWORD_DEV`/`_PROD` onto `SNOWFLAKE_PASSWORD`, and GitHub-hosted runners include Docker). The rest should be fixed before relying on the pipeline:

1. **Password variable name (handled).** The script requires `SNOWFLAKE_PASSWORD`; each job sets it from `secrets.SNOWFLAKE_PASSWORD_DEV` / `_PROD`.
2. **Connection profile.** `--connection` expects a profile name in `~/.snowflake/config.toml`, which does not exist on a fresh runner. The workflow needs a step that writes a config file (for example from a secret) or the script needs to accept connection parameters directly.
3. **Docker (handled).** The script runs `docker build` and `docker push`; `ubuntu-latest` runners include Docker.
4. **Application package.** The script creates a database named after the package and then runs `CREATE APPLICATION ... FROM APPLICATION PACKAGE`; it does not create an application package. Confirm this works end to end in a real account.

## Environments

| Environment | App | Package database | Image repository |
|---|---|---|---|
| dev | `INTERLOCK_DEV` | `INTERLOCK_DEV_PKG` | `interlock_dev_images` |
| prod | `INTERLOCK` | `INTERLOCK_PKG` | `interlock_images` |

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
| Connection / profile errors | No matching profile in `~/.snowflake/config.toml` on the runner (gap 2) |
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
