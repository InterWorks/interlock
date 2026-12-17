# How We Distribute InterLock: Options and Decision

**Status:** open for discussion. This document lays out how clients would get and use InterLock, what works today, and the choices we need to make before building further. Nothing here has been decided.

## The short version

We can build one container image and one codebase for InterLock. We cannot deploy one instance that runs inside Snowflake, Databricks and other platforms at the same time. Each platform has its own packaging, install flow and identity model.

That leaves two real routes. We can ship a thin package per platform that installs inside each client's own account. Or we can host InterLock ourselves and have clients connect their platforms to it. Most of the work to date supports the first route, and a hybrid of both is possible.

Our recommendation is to finish the Snowflake Native App first while keeping platform-specific code behind the provider layer. Treat hosted SaaS as a separate decision, because it changes what clients have to trust us with.

## Where we are today

InterLock is a FastAPI backend and a React frontend, packaged in one Docker image. The deploy script (`deploy-app-package.py`) and the GitHub Actions workflow push that image to Snowflake and create an application named `INTERLOCK_DEV` or `INTERLOCK`.

Those are test and staging deployments in our own Snowflake account. Clients cannot reach them. A client install needs a published listing, and none exists yet. The README's instructions to find InterLock in the Snowflake Marketplace describe the end state, not the current one.

The Snowflake deployment itself is also not yet working end to end. [CI_CD_SETUP.md](CI_CD_SETUP.md) lists the known gaps.

## How a client would use InterLock in Snowflake

Snowflake splits the world into a provider (us) and consumers (our clients). The flow looks like this:

1. **We build a versioned application package.** It holds the manifest, the setup script, the service specification and the container image.
2. **We publish it through a listing.** A private listing goes to named client accounts. A public Marketplace listing is open to everyone but goes through Snowflake's review.
3. **A client installs it from the listing in Snowsight.** The app is created inside their account. We never see their data, and they do not need Docker or our repository.
4. **The client grants the app its privileges.** These include creating a compute pool and binding a service endpoint, plus whatever access InterLock needs to manage roles.
5. **The client starts the service and opens the app.** The container runs on a compute pool in their account, and they pay for that compute.

Because the app runs in the client's account, there is nothing for us to deploy per client. We publish a new version, and clients upgrade.

## Can a client use the app today?

No. The code does not yet support this end to end, and the blockers are specific:

- **Nothing has run on a live account.** The manifest (`app/manifest.yml`), the application package and stage, the service specification and the in-app connection are written, but none has been tested against Snowflake.
- **Unproven service.** The `start_service` procedure and the web endpoint have not run, so we do not yet know the app opens.
- **No release path.** Versioning, release directives and a listing are not set up. Each deploy drops and recreates the app, which cannot be used for client installs.

Earlier versions of this repo also lacked a manifest, created a plain database instead of an application package, hardcoded the production image path and connected inside the container with a profile that does not exist. Those are now addressed in code and waiting on a live test.

[SPCS_DEPLOYMENT_GUIDE.md](SPCS_DEPLOYMENT_GUIDE.md) describes the deploy as it stands.

## Two questions we have to answer first

**What can the app do in a client's account?** InterLock administers role-based access control across an entire account. Native Apps can request only a limited set of account-level privileges. We need to confirm against Snowflake's documentation that the allowed list is enough, because the answer could change the architecture.

**Who is the user?** InterLock has no sign-in of its own. In a Native App, Snowflake controls who can open the app through application roles. The service then runs with the app's privileges, not the individual user's. Our audit log records who made each change, so we need to confirm how the signed-in user's identity reaches the service. Snowflake can pass it along, but we have not tested it.

## What can be shared across platforms

Much of the codebase is already platform-neutral:

- The backend, frontend and container image are the same everywhere.
- Database-specific code lives in `src/infrastructure/databases/<provider>/`. Databricks exists as a placeholder provider.
- Each platform needs its own wrapper: the manifest or app definition, the install steps and the way the app authenticates.

Adding Databricks would mean a real provider plus a new wrapper. It would not mean a second product. The wrapper work is not trivial, though. Databricks has its own app model, and we have not yet checked its current packaging rules.

## The options

| | Per-platform installs | Hosted SaaS | Hybrid |
|---|---|---|---|
| How it works | One image, one wrapper per platform, installed in each client's account | We run one deployment. Clients connect their platforms with OAuth or key-pair credentials | Native installs for some clients, hosted for the rest |
| Client data | Stays in the client's account | Our service reads and changes it remotely | Depends on the client |
| Client trust required | Low. The app runs in their account | High. We hold access to their access controls | Mixed |
| Our deploy effort | One release per platform | One release in total | Both |
| Ongoing cost to us | Low hosting cost, since clients pay for compute | We pay for hosting and operations | Both |
| Fit for a governance tool | Strong | Harder sell to security teams | Flexible |
| Status in this repo | In progress for Snowflake | Listed as "not yet" | Not started |

Hosted SaaS is the only route where we deploy once and serve every platform. It is also the one many security teams will resist, since it asks them to give an outside service control over who can see their data.

## Recommendation

1. **Finish the Snowflake Native App.** Build the manifest, fix the package and stage, and get one working install in our own account. Then publish a private listing to a pilot client before considering the Marketplace.
2. **Keep platform code behind the provider layer.** The app should choose its provider and authentication method at runtime, and domain and API code should not name any one platform. Keep the Snowflake packaging files together, so a Databricks equivalent can sit beside them.
3. **Decide on hosted SaaS separately.** It needs its own review of security, support and pricing, and it should not block the Snowflake work.

## Decisions we need

- Which client groups will accept an app running in their own account, and which will not?
- Do we want a hosted option, and are we prepared to operate it?
- Is Snowflake the only platform for the first year, or does a Databricks client need us sooner?
- Do we publish through private listings only at first, or aim for the Marketplace?
- Can the Native App privilege model support what InterLock needs to do?

## Next steps

If we proceed with the Native App route, the work runs in this order. The detail sits in the deploy guides linked above.

1. Done in code, awaiting a live test: the manifest and README, and a deploy that creates an application package and stage.
2. Done in code, awaiting a live test: the service specification per environment, the image platform and the in-app connection.
3. Start the service in our dev account and confirm the endpoint opens.
4. Settle the privilege and user-identity questions.
5. Add versioning and a private listing for a pilot client.
