# FlowPilot AI

A workflow platform where AI agents process customer enquiries and propose actions,
and a person approves each action before anything leaves the system.

**Status: stage 4 of 12, foundations only.** The API, database connection, web app and
CI workflow are in place. Login, agents, approvals and the dashboard are not built yet.

## Run it locally

You need Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/),
Node 22.12 or newer, and PostgreSQL 18 (on Windows, inside WSL).

1. Copy the settings file. The defaults work for local development.

   ```sh
   cp .env.example .env
   ```

2. Start the development database. It is a private server on port 5433 that needs no
   admin rights and does not affect any other PostgreSQL server.

   ```sh
   bash scripts/dev-db.sh start        # Linux, or inside WSL
   wsl bash scripts/dev-db.sh start    # Windows, from PowerShell
   ```

3. Start the API at http://127.0.0.1:8010 (interactive docs at `/api/docs`).

   ```sh
   cd backend
   uv sync
   uv run alembic upgrade head
   uv run uvicorn --factory app.main:create_app --port 8010 --reload
   ```

4. In another terminal, start the web app at http://127.0.0.1:5180.

   ```sh
   cd frontend
   npm ci
   npm run dev
   ```

## Run the checks

| Where | Command | What it covers |
|---|---|---|
| `backend` | `uv run pytest tests/unit` | Tests that need no services |
| `backend` | `uv run pytest` | All tests, including PostgreSQL |
| `backend` | `uv run ruff check .` and `uv run mypy` | Lint and types |
| `frontend` | `npm test` | Component and API client tests |
| `frontend` | `npm run lint` and `npm run build` | Lint, types and production build |

Integration tests fail, rather than skip, when `TEST_DATABASE_URL` is missing. They
refuse any database whose name does not end in `_test`.

## Layout

```text
backend/app/api/    HTTP routes
backend/app/core/   Configuration, logging, errors, request IDs
backend/app/db/     Database engine, sessions and model base
backend/migrations/ Alembic migrations
frontend/src/       React app
scripts/dev-db.sh   Local PostgreSQL
```
