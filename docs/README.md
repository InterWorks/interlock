# InterLock Documentation

Engineering documentation for InterLock, tracked in the repository. Internal-only
business, sales, and roadmap material (Blueprints, Scope, Roadmap, feature reference
docs) lives in the gitignored `Documentation/` folder and is not part of this index.

## Getting started

- [getting-started/QUICKSTART.md](getting-started/QUICKSTART.md) - fastest way to run the FastAPI + React stack locally
- [getting-started/GETTING_STARTED.md](getting-started/GETTING_STARTED.md) - full setup-to-production walkthrough, including CI/CD
- [getting-started/LOCAL_SETUP.md](getting-started/LOCAL_SETUP.md) - connecting the app to a real Snowflake trial account
- [getting-started/INTERLOCK_OVERVIEW.md](getting-started/INTERLOCK_OVERVIEW.md) - product and architecture overview
- [getting-started/ADDING_A_DATABASE_PROVIDER.md](getting-started/ADDING_A_DATABASE_PROVIDER.md) - how to add a non-Snowflake database provider
- [getting-started/GOOD_PRACTICE.md](getting-started/GOOD_PRACTICE.md) - general enterprise architecture practices
- [getting-started/FAQ.md](getting-started/FAQ.md)

## Architecture

- [ARCHITECTURE.md](ARCHITECTURE.md) - current architecture and target evolution

## Deployment

- [deployment/CI_CD_SETUP.md](deployment/CI_CD_SETUP.md) - GitFlow branching and CI/CD setup
- [deployment/CI_CD_QUICK_REFERENCE.md](deployment/CI_CD_QUICK_REFERENCE.md) - quick reference for the above
- [deployment/SNOWFLAKE_CI_SETUP.sql](deployment/SNOWFLAKE_CI_SETUP.sql) - one-time Snowflake warehouse, role and user for CI (dev and prod)
- [deployment/DISTRIBUTION_OPTIONS.md](deployment/DISTRIBUTION_OPTIONS.md) - how clients get and use InterLock (Snowflake, Databricks, hosted): options and open decisions
- [deployment/SPCS_DEPLOYMENT_GUIDE.md](deployment/SPCS_DEPLOYMENT_GUIDE.md) - deploying InterLock to Snowflake via SPCS
- [deployment/SPCS_QUICKSTART.md](deployment/SPCS_QUICKSTART.md) - quick reference for SPCS deployment

## Features

- [features/FEATURE_COMPLETION.md](features/FEATURE_COMPLETION.md) - current feature completion status
