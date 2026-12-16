# InterLock Product Vision

InterLock is a governance control plane for cloud data platforms that runs **inside the customer's own environment**. Snowflake is the first supported platform (delivered as a Native App on SPCS); Databricks and other platforms are planned, via a provider abstraction in the infrastructure layer (see [getting-started/ADDING_A_DATABASE_PROVIDER.md](getting-started/ADDING_A_DATABASE_PROVIDER.md)). It centralises role design, row/column-level security, segregation-of-duties controls, health checks, monitoring and drift detection in one operator-facing application, backed by a durable metadata layer in the customer's account. Customer data never leaves the customer's platform.

## Problem statement

Many RBAC implementations on cloud data platforms (Snowflake first) have mature naming schemes and workable control-table patterns, but suffer from hidden behaviour, manual coordination across several tables, and expensive redeploy flows. InterLock keeps proven naming conventions while removing that operational burden.

## Product goals

- Make platform access design visible and reviewable from a single app.
- Preserve organisation naming conventions and access-level standards.
- Model bespoke access explicitly rather than relying on undocumented side effects.
- Reconcile idempotently rather than redeploying brute-force.
- Stay platform-agnostic at the core, with Snowflake as the reference provider and Databricks and others to follow.
- Cover RLS/CLS, SoD, drift remediation, monitoring, compliance reporting and migration tooling.

## Design principles

- Preserve client naming conventions where they improve clarity and migration safety.
- Simplify the control model before automating it.
- Make exceptions explicit and auditable.
- Keep bootstrap logic idempotent and narrow.
- Prefer clear operator workflows over clever hidden behaviour.

## Where to go next

| Topic | Location |
| --- | --- |
| Architecture | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Local setup | [getting-started/LOCAL_SETUP.md](getting-started/LOCAL_SETUP.md) |
| Adding a platform provider | [getting-started/ADDING_A_DATABASE_PROVIDER.md](getting-started/ADDING_A_DATABASE_PROVIDER.md) |
| Snowflake SPCS / Native App deployment | [deployment/SPCS_DEPLOYMENT_GUIDE.md](deployment/SPCS_DEPLOYMENT_GUIDE.md) |
| CI/CD (GitHub Actions) | [deployment/CI_CD_SETUP.md](deployment/CI_CD_SETUP.md) |
