# InterLock Developer Guide

From a fresh clone to a deployed change. For just running the app, use [QUICKSTART.md](./QUICKSTART.md); for connecting to Snowflake, [LOCAL_SETUP.md](./LOCAL_SETUP.md).

> Deployment today targets Snowflake. Other platforms will need their own deploy path ([ADDING_A_DATABASE_PROVIDER.md](./ADDING_A_DATABASE_PROVIDER.md)).

## The three ways InterLock runs

| | **Local** | **Dev** | **Prod** |
|---|---|---|---|
| Purpose | Develop and debug | Verify merged work in a real deployed app | Production |
| What runs | FastAPI (`:8000`) and React (`:5173`) on your machine | The container app `INTERLOCK_DEV` in Snowflake | The container app `INTERLOCK` in Snowflake |
| Started by | You | A push or merge to `dev-layer` (automatic) | A merge to `main`, then a reviewer approves the run |
| Snowflake profile | `developer-testing` | `dev-interlock` (CI writes it) | `prod-interlock` (CI writes it) |
| Snowflake identity | Your own user and role | `INTERLOCK_CI_DEV` / `INTERLOCK_DEPLOYER_DEV` / `INTERLOCK_CI_WH_DEV` | `INTERLOCK_CI` / `INTERLOCK_DEPLOYER` / `INTERLOCK_CI_WH` |
| Credentials live in | `~/.snowflake/connections.toml` or `SNOWFLAKE_*` variables | GitHub `development` environment secrets | GitHub `production` environment secrets |
| Set up with | [QUICKSTART.md](./QUICKSTART.md), [LOCAL_SETUP.md](./LOCAL_SETUP.md) | [CI_CD_SETUP.md](../deployment/CI_CD_SETUP.md) | [CI_CD_SETUP.md](../deployment/CI_CD_SETUP.md) |

Dev and prod are separate on purpose: everything dev has a `_DEV` suffix, with its own Snowflake user, role, warehouse and GitHub secrets.

> **Current limitation:** the deploy script's application-package step and the SPCS service spec have not been confirmed against a live account, so a deploy may fail or the deployed app may have no UI yet. See "Known pipeline gaps" in [CI_CD_SETUP.md](../deployment/CI_CD_SETUP.md) and [SPCS_DEPLOYMENT_GUIDE.md](../deployment/SPCS_DEPLOYMENT_GUIDE.md).

## Prerequisites

- Git, Python 3.11+, Node.js 22+
- Docker (only to build or deploy the container image)
- A Snowflake account with a role that can create databases and image repositories
- GitHub access to the repository

## Install

```bash
git clone <this-repository-url>
cd interlock
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd frontend && npm install && cd ..
```

## Credentials

There are two separate mechanisms:

| Used by | Where credentials live |
|---|---|
| The running app (backend) | `SNOWFLAKE_CONNECTION` (a named profile) **or** `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_ROLE` environment variables (see [LOCAL_SETUP.md](./LOCAL_SETUP.md)) |
| `deploy-app-package.py` (manual runs) | A named profile in `~/.snowflake/connections.toml`, plus `SNOWFLAKE_PASSWORD` for registry login. CI builds its own profile from secrets |
| GitHub Actions | Environment secrets (`development` / `production`) (see [CI_CD_SETUP.md](../deployment/CI_CD_SETUP.md)) |

### Connection profiles

Keep one profile per purpose in `~/.snowflake/connections.toml`:

| Profile | Purpose | Who uses it |
|---|---|---|
| `developer-testing` | Your own account/role for local work: running the backend (`SNOWFLAKE_CONNECTION`) and trying out `deploy-app-package.py` | You, on your machine |
| `dev-interlock` | The deployed **dev** app (`INTERLOCK_DEV`) that changes are verified in | CI (`deploy_dev`); manual use only for debugging |
| `prod-interlock` | The deployed **production** app (`INTERLOCK`) | CI (`deploy_prod`) only |

CI creates `dev-interlock` and `prod-interlock` itself from GitHub environment secrets, so you only need them locally if you are debugging a deploy. You never need `prod-interlock` to develop.

Example `~/.snowflake/connections.toml` (use a profile per table):

```toml
[developer-testing]
account = "ORG-ACCOUNT"
user = "your_username"
password = "your_password"
warehouse = "COMPUTE_WH"
role = "YOUR_ROLE"
```

Never commit credentials; keep this file out of the repository (`chmod 600 ~/.snowflake/connections.toml`).

Check a profile works:

```bash
python -c "import snowflake.connector as s; c=s.connect(connection_name='developer-testing'); print('ok'); c.close()"
```

## Develop locally

```bash
git checkout -b feat/your-feature dev-layer     # always branch from dev-layer
export SNOWFLAKE_CONNECTION=developer-testing   # connection profile; required before the backend starts
python -m src.api.main                          # backend :8000
cd frontend && npm run dev                      # frontend :5173
```

Run tests before pushing:

```bash
pytest tests/                    # backend
cd frontend && npm test          # frontend
```

## Branching and deployment

```
feat/*  ──PR──►  dev-layer  ──PR──►  main
                    │                  │
            deploy_dev (auto)    deploy_prod (needs approval)
                    ▼                  ▼
             INTERLOCK_DEV         INTERLOCK
```

1. Push your branch and open a pull request into `dev-layer`.
2. After review and merge, the `deploy_dev` job deploys `INTERLOCK_DEV`. Test there.
3. Open a pull request `dev-layer` → `main` (2 approvals).
4. After merge, approve the `deploy_prod` run in **Actions** (required reviewers on the `production` environment).

Full pipeline configuration, variables and known gaps: [CI_CD_SETUP.md](../deployment/CI_CD_SETUP.md). Quick reference: [CI_CD_QUICK_REFERENCE.md](../deployment/CI_CD_QUICK_REFERENCE.md).

## Deploying manually

```bash
export SNOWFLAKE_PASSWORD="your_password"
python deploy-app-package.py --connection developer-testing --environment dev   # try a deploy from your machine
```

Manual deploys are for testing the deploy itself. `--environment dev` updates the same `INTERLOCK_DEV` app CI deploys to, so tell the team before overwriting it. Production (`prod-interlock`) is deployed by CI only, after the `main` approval; don't run it by hand.

Details of what this creates: [SPCS_DEPLOYMENT_GUIDE.md](../deployment/SPCS_DEPLOYMENT_GUIDE.md) and [SPCS_QUICKSTART.md](../deployment/SPCS_QUICKSTART.md). The image runs the FastAPI server and serves the built React app on port 8000.

## Troubleshooting

| Problem | Fix |
|---|---|
| Cannot connect to Snowflake | Check the account identifier format (`xy12345.us-east-1`), credentials and warehouse; test with the snippet above |
| App connects but the schema is missing | Run the Setup Wizard on the Home page |
| Deployment didn't trigger | Dev deploys only run on pushes to `dev-layer`; prod runs on pushes to `main` and waits for reviewer approval in **Actions** |
| Docker build fails | `docker ps`, then `docker build --progress=plain -t interlock:latest .` |
