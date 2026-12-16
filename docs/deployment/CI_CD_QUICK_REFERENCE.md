# CI/CD Quick Reference

Full detail, including known pipeline gaps: [CI_CD_SETUP.md](CI_CD_SETUP.md).

## Flow

```
feat/*  ──PR──►  dev-layer  ──PR──►  main
                    │                  │
             deploy_dev (auto)   deploy_prod (manual)
                    ▼                  ▼
             INTERLOCK_DEV         INTERLOCK
```

## GitHub environment secrets (Settings → Environments → `development` / `production`)

| Dev | Prod |
|---|---|
| `SNOWFLAKE_CONNECTION_DEV` | `SNOWFLAKE_CONNECTION_PROD` |
| `SNOWFLAKE_PASSWORD_DEV` | `SNOWFLAKE_PASSWORD_PROD` |

Optional: `DOCKERFILE_PATH` repository variable (default `Dockerfile`).

The deploy script itself reads `SNOWFLAKE_PASSWORD`; the workflow maps the `_DEV`/`_PROD` secret onto it for each job.

## Common commands

```bash
# Start a feature
git checkout -b feat/my-feature dev-layer
git push origin feat/my-feature        # then open a PR targeting dev-layer

# Deploy from your machine
export SNOWFLAKE_PASSWORD="..."
python deploy-app-package.py --connection <profile> --environment dev
```

## Environments

| | App | Package DB | Image repo | Trigger |
|---|---|---|---|---|
| dev | `INTERLOCK_DEV` | `INTERLOCK_DEV_PKG` | `interlock_dev_images` | Auto on merge to `dev-layer` |
| prod | `INTERLOCK` | `INTERLOCK_PKG` | `interlock_images` | Manual approval on `main` (required reviewers) |

## Checking a deployment

**Actions** → the `Deploy` workflow run → `deploy_dev` or `deploy_prod` job log.

## Troubleshooting

- **Dev job didn't run:** you must merge to `dev-layer`, not `main`.
- **Prod job waiting:** the `production` environment requires reviewer approval; approve the run in **Actions**.
- **Profile not found / app package errors:** see the known pipeline gaps in CI_CD_SETUP.md.
