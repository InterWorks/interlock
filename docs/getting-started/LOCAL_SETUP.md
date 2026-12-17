# Local Development Against a Snowflake Account

Connect a locally running InterLock to a Snowflake account (a trial account is fine). For just running the app, see [QUICKSTART.md](./QUICKSTART.md).

## Prerequisites

- A Snowflake account ([trial signup](https://signup.snowflake.com)) and a user with a role that can create a database and schema (ACCOUNTADMIN on a trial)
- Python 3.11+, Node.js, and the repository cloned

## 1. Find your account identifier

In Snowsight, open your account menu and copy the account identifier (for example `xy12345.us-east-1`, or `orgname-accountname`). It is also the host part of your Snowflake URL.

## 2. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Provide credentials

The app's Snowflake client reads its connection from environment variables when it is not running inside Snowflake. **They must be set before the backend starts**: with none set, queries fail with `Default connection with name 'default' cannot be found`.

**Option A: a named profile** from `~/.snowflake/connections.toml` (the same profiles `deploy-app-package.py` uses):

```bash
export SNOWFLAKE_CONNECTION="developer-testing"
```

**Option B: individual settings** (these override values from the profile if both are set):

```bash
export SNOWFLAKE_ACCOUNT="xy12345.us-east-1"
export SNOWFLAKE_USER="your_user"
export SNOWFLAKE_PASSWORD="your_password"
export SNOWFLAKE_WAREHOUSE="COMPUTE_WH"
export SNOWFLAKE_ROLE="ACCOUNTADMIN"
# optional: SNOWFLAKE_DATABASE, SNOWFLAKE_SCHEMA
```

Put them in your shell profile or a local file you source yourself. Only `.env` (not `.env.local`) is in `.gitignore`, so if you keep credentials in a file, name it `.env` or add your filename to `.gitignore` first.

See [GETTING_STARTED.md](./GETTING_STARTED.md) for the profile format.

## 4. Start the app

```bash
python -m src.api.main                       # backend, http://localhost:8000
cd frontend && npm install && npm run dev    # frontend, http://localhost:5173
```

## 5. Create the governance schema

Open the app and run the **Setup Wizard** on the Home page. It verifies the connection, creates the governance database and schema, creates the control tables (generated from the control schema spec) and verifies permissions. You do not need to create these objects by hand.

## Troubleshooting

| Problem | Check |
|---|---|
| `Default connection with name 'default' cannot be found` / missing credentials | `echo $SNOWFLAKE_CONNECTION` (or `$SNOWFLAKE_ACCOUNT` and the other variables) are set in the shell that launched the backend; restart it after setting them |
| Connection failed | Account identifier format (`xy12345.us-east-1`, not just `xy12345`), password, existing warehouse, and any network policy or IP allow-list |
| Setup wizard stages incomplete | The role lacks privileges to create databases/schemas |

Test credentials directly:

```python
import snowflake.connector
conn = snowflake.connector.connect(
    account="xy12345.us-east-1", user="your_user",
    password="your_password", warehouse="COMPUTE_WH")
print(conn.cursor().execute("SELECT CURRENT_USER()").fetchone())
conn.close()
```

## Security

- Never commit credentials.
- Use a dedicated user and the least-privileged role that works.
- Rotate trial credentials periodically.

See also: [ARCHITECTURE.md](../ARCHITECTURE.md).
