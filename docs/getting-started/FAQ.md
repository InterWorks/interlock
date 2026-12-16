# Frequently Asked Questions

## General

### How is InterLock different from using Snowflake directly?
Snowflake enforces access control; you normally manage it with SQL. InterLock is a governance layer on top: visual role hierarchies, reviewable deployment plans, drift detection, segregation-of-duties checks, templates and an audit trail. It generates the SQL for you and shows a preview before anything is applied.

### Does it replace the platform's built-in RBAC?
No. The platform (currently Snowflake) still enforces access. InterLock plans, applies, tracks and audits it.

### Do I need SQL knowledge?
Not for day-to-day workflows. Generated SQL is available for review.

### Can I use my existing Snowflake roles?
Yes. InterLock reads the existing role structure and the Migration Studio helps consolidate or reorganise it gradually; you don't have to start from scratch.

### Does it replace my identity provider?
No. The IdP manages users, authentication and groups; InterLock governs which platform roles those users receive.

### Which platforms are supported?
Snowflake. Databricks and other platforms are planned. A Databricks provider exists as a placeholder (reads return empty, writes are refused) until its access model is mapped. See [ADDING_A_DATABASE_PROVIDER.md](./ADDING_A_DATABASE_PROVIDER.md).

## Features

### Can I undo an action?
Not through the UI yet. Every action is in the audit trail, so you can see what was done and reverse it with another action. Rollback from the audit log is an idea under consideration.

### How long do exceptions last?
You set the expiry when you create the exception (the default is 30 days). Check the SoD workspace and current release notes for how expiry is enforced in your version before relying on automatic revocation.

### What happens when a role assignment conflicts with an SoD rule?
The conflict is flagged. You can choose different roles, request a time-bound exception, or cancel.

### Can I export role structures for audits?
Yes, from **Governance Templates**.

### How often should I run health checks?
Weekly, and after major changes. Note that some health-check scanners currently return placeholder data rather than querying `SNOWFLAKE.ACCOUNT_USAGE`, so findings are not yet a substitute for a real audit.

### Can I preview changes before applying them?
Yes. Role and policy deployments show a SQL preview and plan before execution.

## Security and compliance

### Is InterLock secure?
It is designed to run inside your own platform account (as a Snowflake Native App on SPCS), so data stays in your account. Every governed action is audit-logged. Before relying on it for production compliance, review: app-level authentication and role-based access to the app, secrets management, and audit-trail retention. Multi-user authentication for the app itself is not yet complete.

### Is it HIPAA / SOC 2 / PCI compliant?
InterLock has not been formally certified. The underlying Snowflake platform has its own compliance attestations; InterLock's own controls would need a formal assessment.

### Are policy changes audited?
Yes: who, when, what changed, and the justification for exceptions. The audit trail can be exported.

### Can I recover a deleted role?
Not automatically. The deletion is in the audit trail, so you can see what it looked like and recreate it. Consider archiving instead of deleting.

## Technical

### Where does InterLock store its data?
In control tables in a governance database and schema in your platform account, created by the Setup Wizard (`src/infrastructure/persistence/control_schema_spec.py` is the source of truth).

### Does it slow down Snowflake?
No. It reads metadata and runs the governance statements you approve; it does not monitor continuously.

### Can I integrate with CI/CD?
InterLock exposes a FastAPI backend (`/docs` lists endpoints), and the app itself is deployed through GitHub Actions. Automating governance changes from your own pipelines through the API is possible but not a packaged feature.

### Does it work as a Snowflake Native App?
Yes: it is deployed as a container-based (SPCS) Native App; see [SPCS_DEPLOYMENT_GUIDE.md](../deployment/SPCS_DEPLOYMENT_GUIDE.md). The container runs FastAPI and serves the React app; the SPCS service specification (`service_spec.yml`) and the `start_service` procedure in `setup_script.sql` are not yet validated against a live account.

## Getting started

### How do I start?
[QUICKSTART.md](./QUICKSTART.md) to run it, [LOCAL_SETUP.md](./LOCAL_SETUP.md) to connect to Snowflake.

### Is there a demo mode?
The app includes sample/demo data for exploring workflows; use the Setup Wizard and Home page options. Demo data is separate from your real roles.

## Troubleshooting

### I can't see my roles
You may be viewing demo data, the connection may not be configured (see [LOCAL_SETUP.md](./LOCAL_SETUP.md)), or the connecting role may lack privileges to read role metadata.

### An exception expired but access remained
Check the audit trail for the expiry event, revoke manually if needed, and report it with the exception ID and times.

### Provisioning says required fields are missing
Standard users need email, first name, last name and department.

### The audit trail isn't showing recent changes
Check the date range and filters, then refresh. If events are still missing, report the action, time and user.

### SoD conflicts reappeared
The exception has probably expired. Check when it expired in the audit trail and create a new one if the need remains.

## Help

Use the in-app Knowledge Base, other docs in this folder, or the InterLock team. Feature requests and bug reports go to the team with steps to reproduce and a use case.
