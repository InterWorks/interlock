# Getting Started with InterLock

InterLock is a governance control plane for cloud data platforms: role-based access control, row/column-level security, segregation of duties, health checks, monitoring and compliance reporting, with no SQL required for day-to-day workflows. **Snowflake is the first supported platform**; Databricks and others are planned through a provider abstraction (see [ADDING_A_DATABASE_PROVIDER.md](./ADDING_A_DATABASE_PROVIDER.md)).

## Where to start

| I want to... | Read |
|---|---|
| Run the app locally (FastAPI + React) | [QUICKSTART.md](./QUICKSTART.md) |
| Connect it to a real Snowflake account | [LOCAL_SETUP.md](./LOCAL_SETUP.md) |
| Understand local vs dev vs prod, and set up, branch and deploy as a developer | [GETTING_STARTED.md](./GETTING_STARTED.md) |
| Understand what it does and how it is built | [INTERLOCK_OVERVIEW.md](./INTERLOCK_OVERVIEW.md), [../ARCHITECTURE.md](../ARCHITECTURE.md) |
| Get answers to common questions | [FAQ.md](./FAQ.md) |
| Add support for another database platform | [ADDING_A_DATABASE_PROVIDER.md](./ADDING_A_DATABASE_PROVIDER.md) |
| Deploy to Snowflake / configure CI/CD | [../deployment/](../deployment/) |
| General engineering practices | [GOOD_PRACTICE.md](./GOOD_PRACTICE.md) |

## The app at a glance

The React frontend (`frontend/`) runs over the FastAPI backend (`src/api/`); the container image serves both. The original Streamlit app has been removed.

Main areas: Home (setup wizard), RBAC, FGAC (row/column security), SoD, Health Checks, User Management, Auth & Network, Monitoring, Integrations, Data Governance, Migration Studio, Governance Templates, Knowledge Base, Settings.

## Current status

- **Working:** the governance workflows in the UI and API, role hierarchy and drift analysis, policy templates, audit logging, and the Snowflake provider (client, SQL dialect, setup service, RBAC execution gateway).
- **Partial:** health-check scanners return placeholder data rather than querying `ACCOUNT_USAGE`; Databricks is a placeholder provider; several integration, compliance and migration actions are explicitly marked not implemented in the UI.
- **Not yet:** app-level multi-user authentication, hosted/SaaS deployment, other database providers.

For the authoritative, current picture see [../ARCHITECTURE.md](../ARCHITECTURE.md) and [../features/](../features/).

## Getting help

Use the in-app Knowledge Base, the [FAQ](./FAQ.md), or ask the InterLock development team.
