# Working on this code

For people and coding agents. The design is in [docs/architecture.md](docs/architecture.md).

## Rules that must not be broken

- **Nothing reaches a customer without a person's approval.** Agent tools only create
  proposals. Only `services/approvals.py` queues an email, and only `delivery/` sends one.
- **Agents never get a database session, an ID or a recipient to choose.** They call tools in
  `backend/app/tools`, which take the enquiry from the run.
- **Limits live in code, not only in prompts.** If an agent must not do something, make the
  tool refuse it or add it to `workflows/policy.py`, and test it.
- **Every query for workspace data filters by the signed-in user's workspace.** Another
  workspace's record answers 404, not 403.
- **Changes to important data write an audit event in the same transaction.**
- **Never log or return** API keys, passwords, session tokens or customers' text.
- **No invented AI results**, in the app, seed data or docs. Evaluation figures come from a
  file in `backend/evals/results`.

## Where things go

| To change | Edit |
|---|---|
| What an agent is told | `backend/app/agents/prompts.py` |
| What an agent may do | `backend/app/tools/`, then list it in `registry.py` |
| Which steps run | `backend/app/workflows/policy.py` |
| A business rule | `backend/app/services/` (routes stay thin) |
| A table | `backend/app/models/` and a new migration; never edit an old one |
| A route | `backend/app/api/routes/`, plus the table in `docs/api.md` (a test checks it) |
| A page | `frontend/src/pages/`, data loading in `frontend/src/api/queries.ts` |

New migration: `uv run alembic revision --autogenerate -m "what changed"`, then read it.

## Before you finish

From `backend`, with the database running (`bash scripts/dev-db.sh start`):

```sh
uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest
```

From `frontend`:

```sh
npm run lint && npm test && npm run build
```

- Tests use scripted models and never call an AI service. Do not skip a failing test.
- After changing a prompt, tool or step rule, run `uv run python -m evals.run` too. It calls
  the real AI service with made-up enquiries and **empties the test database**, so do not run
  it at the same time as the tests.
- If you change which steps are correct, check the labels in `backend/evals/enquiries.json`.
