# InterLock — Data Platform Governance

InterLock is an enterprise governance platform for cloud data platforms that runs **inside your own platform account**. Snowflake is the first supported platform (delivered as a Native App on SPCS); Databricks and others are planned through a provider abstraction. It gives teams a single control plane for RBAC, row/column-level security, segregation of duties, health checks, and compliance reporting — with a Python/FastAPI backend and a React/TypeScript frontend.

---

## Table of Contents

- [Key Features](#key-features)
- [Repository Structure](#repository-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Environment Variables](#environment-variables)
- [Testing & Building](#testing--building)
- [Branching & Deployment](#branching--deployment)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License & Credits](#license--credits)

---

## Key Features

- **RBAC Orchestration** — design, deploy, and track drift on role-based access control
- **FGAC Planner** — row access policies, column masking, and tag-based dynamic data masking
- **Segregation of Duties** — detect and prevent conflicting role assignments
- **Health Checks** — dormancy, privilege footprint, network perimeter, and grant-alignment audits
- **User Management** — provisioning, deprovisioning, and lifecycle management
- **Monitoring & Alerting** — drift detection, audit trail, and governance violation tracking
- **Integrations** — dbt, Tableau, Matillion, Okta, and other identity/data-tool connectors
- **Compliance Reporting** — SOC2, HIPAA, GDPR, and PCI-DSS report generation
- **Migration Studio & Templates** — plan legacy RBAC migrations, deploy platform/department quick-start templates

---

## Repository Structure

```text
├── src/                     # Backend business logic
│   ├── api/                 # FastAPI routers (v1 endpoints)
│   ├── domain/               # Domain services (RBAC, RLS/CLS, SoD, guardrails, ...)
│   ├── application/          # Use cases / orchestration
│   ├── infrastructure/       # Persistence + provider gateways (Snowflake, Databricks)
│   └── ...
├── frontend/                 # React + TypeScript SPA (Vite)
│   └── src/
│       ├── pages/            # Route-level page orchestrators (RBAC, FGAC, SoD, ...)
│       ├── components/       # Feature component trees, mirroring pages/
│       ├── hooks/             # React Query data hooks
│       ├── services/ api/     # HTTP clients and query key factories
│       └── types/ models/     # Shared TypeScript types/domain models
├── tests/                    # Backend test suite (unit/integration/feature/mocks)
├── frontend/tests/            # Frontend test suite, mirroring frontend/src
├── setup_script.sql            # Native App auto-initialization (runs on client install)
├── manifest.yml                # Native App configuration, permissions, metadata
├── service_spec.yml             # SPCS service specification for the container
├── Dockerfile                   # Builds the React app and runs the FastAPI server
└── .github/workflows/deploy.yml  # CI/CD (dev/prod deploy pipelines)
```

---

## Prerequisites

- **Python 3.11+** (backend) — CI targets 3.11; local dev has been run on 3.13
- **Node.js 22+** and npm (frontend)
- A **Snowflake account** (the first supported platform) with rights to create databases/schemas and install Native Apps (for full end-to-end use)

---

## Quick Start

### Backend (FastAPI)

New here? [docs/getting-started/GETTING_STARTED.md](docs/getting-started/GETTING_STARTED.md) explains the three ways InterLock runs (local, dev, prod) and how to set up each.

```bash
git clone <repo-url>
cd interlock
pip install -r requirements.txt
export SNOWFLAKE_CONNECTION=developer-testing   # a profile in ~/.snowflake/connections.toml (or set SNOWFLAKE_ACCOUNT/USER/PASSWORD/...)
python -m src.api.main        # http://localhost:8000 (API docs at /docs)
```

### Frontend (React SPA)

```bash
cd frontend
npm install
npm run dev
```

The Vite dev server proxies `/api` requests to `http://localhost:8000` by default — run the FastAPI backend alongside it (see `src/api/`) for the SPA to have data to talk to.

### Installing as a Snowflake Native App (client path)

1. In Snowflake, go to **Apps → Marketplace** and search for "InterLock"
2. Click **Install**, select the target database, then **Install** again
3. Launch InterLock and grant the requested permissions

---

## Environment Variables

| Location | Variable | Purpose |
|---|---|---|
| `frontend/.env` | `VITE_API_URL` | Base URL the SPA calls for the FastAPI backend (see `frontend/.env.example`) |

The Native App itself does not require client-supplied credentials — it runs inside the client's Snowflake account and uses Snowflake-native session credentials.

---

## Testing & Building

### Backend

```bash
pytest                 # full backend test suite (tests/unit, tests/integration, tests/feature)
ruff check .            # lint
```

### Frontend

```bash
cd frontend
npm test                # vitest run
npm run lint             # eslint
npm run build             # tsc && vite build
```

---

## Branching & Deployment

Branches map directly to environments:

```text
main         # production — protected, deploys INTERLOCK / INTERLOCK_PKG
  └─ dev-layer    # integration branch — deploys INTERLOCK_DEV / INTERLOCK_DEV_PKG
       └─ feat/*  # feature branches, cut from dev-layer
       └─ fix/*   # fix branches, cut from dev-layer
```

1. Branch from `dev-layer`, naming it `feat/<short-description>` or `fix/<short-description>`.
2. Open a pull request back into `dev-layer`. Once merged, the `deploy_dev` job in `.github/workflows/deploy.yml` deploys automatically to the Development Snowflake environment (`INTERLOCK_DEV`).
3. Verify the change in dev, then open a pull request from `dev-layer` into `main`.
4. Merging into `main` starts the `deploy_prod` job in **Actions**; it waits for a reviewer to approve (the `production` environment) before it deploys to Production (`INTERLOCK`).

See [docs/deployment/CI_CD_SETUP.md](docs/deployment/CI_CD_SETUP.md) for full setup and troubleshooting.

Manual deploy via the Snowflake CLI (bypasses the branch-triggered pipeline — use only when the Actions pipeline itself can't run):

```bash
pip install snowflake-cli-labs
snow app upload --force
snow app version create --version <version>
snow app release create --default
```

---

## Documentation

Architecture notes and getting-started guides live in [`docs/`](docs/README.md), tracked as part of this repository. Internal-only business material (sales/pricing decks, roadmap, detailed feature-reference specs) is kept in a local `Documentation/` folder, which is intentionally excluded from this repository (see `.gitignore`). Check with the team for access to that material if you need it.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for branching, coding conventions, and the checks to run before opening a pull request.

---

## License & Credits

This project is proprietary — all rights reserved. See [LICENSE](LICENSE).

Built on FastAPI, React and Vite, with a pluggable platform provider layer (Snowflake Snowpark today).
