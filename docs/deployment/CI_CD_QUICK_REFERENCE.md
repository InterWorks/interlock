# CI/CD Quick Reference

Full detail, including the setup checklist and known pipeline gaps: [CI_CD_SETUP.md](CI_CD_SETUP.md). Snowflake role/user/warehouse SQL: [SNOWFLAKE_CI_SETUP.sql](SNOWFLAKE_CI_SETUP.sql).

## Flow

```
feat/*  ──PR──►  dev-layer  ──PR──►  main
                    │                  │
             deploy_dev (auto)   deploy_prod (approval)
                    ▼                  ▼
             INTERLOCK_DEV         INTERLOCK
```

## GitHub environment secrets (Settings → Environments → `development` / `production`)

| | Dev | Prod |
|---|---|---|
| Required | `SNOWFLAKE_ACCOUNT_DEV`, `SNOWFLAKE_USER_DEV`, `SNOWFLAKE_PASSWORD_DEV` | `SNOWFLAKE_ACCOUNT_PROD`, `SNOWFLAKE_USER_PROD`, `SNOWFLAKE_PASSWORD_PROD` |
| Optional | `SNOWFLAKE_ROLE_DEV`, `SNOWFLAKE_WAREHOUSE_DEV` | `SNOWFLAKE_ROLE_PROD`, `SNOWFLAKE_WAREHOUSE_PROD` |

Optional: `DOCKERFILE_PATH` repository variable (default `Dockerfile`).

The workflow writes these into a `dev-interlock` / `prod-interlock` profile in `~/.snowflake/connections.toml` and sets `SNOWFLAKE_PASSWORD` for the registry login.

## Common commands

```bash
# Start a feature
git checkout -b feat/my-feature dev-layer
git push origin feat/my-feature        # then open a PR targeting dev-layer

# Deploy from your machine
export SNOWFLAKE_PASSWORD="..."
python deploy-app-package.py --connection developer-testing --environment dev   # testing only; prod deploys via CI
```

## Environments

| | App | Application package | Image repo | Trigger |
|---|---|---|---|---|
| dev | `INTERLOCK_DEV` | `INTERLOCK_DEV_PKG` | `INTERLOCK_DEV_IMG.IMAGES.interlock_dev_images` | Auto on merge to `dev-layer` |
| prod | `INTERLOCK` | `INTERLOCK_PKG` | `INTERLOCK_IMG.IMAGES.interlock_images` | Manual approval on `main` (required reviewers) |

## Checking a deployment

**Actions** → the `Deploy` workflow run → `deploy_dev` or `deploy_prod` job log.

## Troubleshooting

- **Dev job didn't run:** you must merge to `dev-layer`, not `main`.
- **Prod job waiting:** the `production` environment requires reviewer approval; approve the run in **Actions**.
- **Missing secret / app package errors:** see the known pipeline gaps in CI_CD_SETUP.md.
