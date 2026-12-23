# Quickstart

Run the FastAPI backend and React frontend locally.

## Prerequisites

- Python 3.11+ and `pip install -r requirements.txt` (a virtual environment is recommended)
- Node.js and npm (see `frontend/package.json`)
- A Snowflake connection, configured **before** starting the backend (see below). Without one, every query fails with `Default connection with name 'default' cannot be found`.

## Configure the Snowflake connection

The backend reads its connection from the environment. Pick one:

```bash
# Option A: a named profile from ~/.snowflake/connections.toml (simplest)
export SNOWFLAKE_CONNECTION="developer-testing"     # your profile name

# Option B: individual settings
export SNOWFLAKE_ACCOUNT="xy12345.us-east-1" SNOWFLAKE_USER="your_user" \
       SNOWFLAKE_PASSWORD="your_password" SNOWFLAKE_WAREHOUSE="COMPUTE_WH" SNOWFLAKE_ROLE="ACCOUNTADMIN"
```

Set these in the same shell that starts the backend. Details: [LOCAL_SETUP.md](./LOCAL_SETUP.md).

## Run it

**Terminal 1: backend** (with the connection variables set)
```bash
python3 -m src.api.main        # http://localhost:8000  (API docs at /docs, health at /health)
```

**Terminal 2: frontend**
```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

The frontend calls `http://localhost:8000` by default. To point it elsewhere, set `VITE_API_URL` in `frontend/.env.local`. The backend allows CORS from `localhost:3000` and `localhost:5173`.

Open http://localhost:5173 and complete the **Setup Wizard** on the Home page (connection check, database and schema creation, control tables, permission verification).

## Project layout

```
src/api/            FastAPI app (main.py) and v1 routers, one package per domain
src/domain/         Business logic
src/application/    Use cases and dependency injection
src/infrastructure/ Repositories, audit logging, database provider abstraction
frontend/src/       React pages, components, hooks, services, query keys
```

The API surface is large and changes often; treat http://localhost:8000/docs as the source of truth.

## Common commands

```bash
# Backend
pytest tests/

# Frontend (from frontend/)
npm run dev        # dev server
npm run build      # production build
npm run lint
npm test           # if configured; see package.json
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Frontend can't reach API | Check `curl http://localhost:8000/health` and `VITE_API_URL` |
| Port 8000 / 5173 in use | `lsof -i :8000` (or `:5173`), then stop that process |
| Broken frontend install | `rm -rf node_modules package-lock.json && npm install` |
| `Default connection with name 'default' cannot be found` | No Snowflake connection configured. Set `SNOWFLAKE_CONNECTION` (or the individual `SNOWFLAKE_*` variables) in the shell that starts the backend, then restart it. See [LOCAL_SETUP.md](./LOCAL_SETUP.md) |
| Other connection errors | See [LOCAL_SETUP.md](./LOCAL_SETUP.md) |
