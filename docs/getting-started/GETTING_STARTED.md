# InterLock Developer Guide

From a fresh clone to a deployed change. For just running the app, use [QUICKSTART.md](./QUICKSTART.md); for connecting to Snowflake, [LOCAL_SETUP.md](./LOCAL_SETUP.md).

> Deployment today targets Snowflake. Other platforms will need their own deploy path ([ADDING_A_DATABASE_PROVIDER.md](./ADDING_A_DATABASE_PROVIDER.md)).

## Prerequisites

- Git, Python 3.11+, Node.js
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
| `deploy-app-package.py` | A named profile in `~/.snowflake/config.toml`, plus `SNOWFLAKE_PASSWORD` for registry login |
| GitHub Actions | Environment secrets (`development` / `production`) (see [CI_CD_SETUP.md](../deployment/CI_CD_SETUP.md)) |

Example `~/.snowflake/config.toml` profile:

```toml
[dev-interlock]
account = "dev123.us-east-1"
user = "your_username"
password = "your_password"
warehouse = "COMPUTE_WH"
role = "ACCOUNTADMIN"
```

Never commit credentials; keep this file out of the repository (`chmod 600 ~/.snowflake/config.toml`).

Check a profile works:

```bash
python -c "import snowflake.connector as s; c=s.connect(connection_name='dev-interlock'); print('ok'); c.close()"
```

## Develop locally

```bash
git checkout -b feat/your-feature dev-layer     # always branch from dev-layer
export SNOWFLAKE_CONNECTION=dev-interlock       # connection profile; required before the backend starts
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
            deploy_dev (auto)    deploy_prod (manual)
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
python deploy-app-package.py --connection dev-interlock --environment dev     # default env is dev
python deploy-app-package.py --connection prod-interlock --environment prod   # only after the prod approval process
```

Details of what this creates: [SPCS_DEPLOYMENT_GUIDE.md](../deployment/SPCS_DEPLOYMENT_GUIDE.md) and [SPCS_QUICKSTART.md](../deployment/SPCS_QUICKSTART.md). The image runs the FastAPI server and serves the built React app on port 8000.

## Troubleshooting

| Problem | Fix |
|---|---|
| Cannot connect to Snowflake | Check the account identifier format (`xy12345.us-east-1`), credentials and warehouse; test with the snippet above |
| App connects but the schema is missing | Run the Setup Wizard on the Home page |
| Deployment didn't trigger | Dev deploys only run on merges to `dev-layer`; prod is manual |
| Docker build fails | `docker ps`, then `docker build --progress=plain -t interlock:latest .` |
