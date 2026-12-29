# FlowPilot AI

A workflow platform where AI agents process customer enquiries and propose actions,
and a person approves each action before anything leaves the system.

**Status:** the backend, web app and agents are finished and tested, and the agents have been
measured on Gemini with 26 made-up enquiries (see [AI evaluation](#ai-evaluation)). GitHub
Actions runs the tests, builds the Docker images and starts the whole stack on every push. It
has **not been deployed to a server**, run with the agents on in Docker, or tried with a real
email provider.

| Read more | |
|---|---|
| [Architecture](docs/architecture.md) | Diagrams, main decisions and known limits |
| [API](docs/api.md) | Every route and who may use it |
| [AI evaluation](docs/evaluation.md) | Method, results and problems found |
| [Deployment](docs/deployment.md) | Docker, servers and backups |
| [AGENTS.md](AGENTS.md) | Rules for changing the code |

## Screenshots

The customers are made up. The drafts and agent steps are real output from
`gemini-3.5-flash-lite`.

**Approving a reply.** The reviewer sees the customer's message next to the agent's draft.

![Approvals page with a drafted reply and the buttons to approve, edit or reject it](docs/screenshots/approval.png)

**One workflow run.** Every agent and tool call is recorded. Here the AI service refused a call
because of its rate limit, and the run still finished on the second attempt.

![Workflow run page listing the steps of each agent with their result and time](docs/screenshots/workflow-run.png)

**Overview.** The two failed workflows also hit the free tier's rate limit. Both enquiries
succeeded when they were run again.

![Overview page with proposals waiting for a decision and the workflow figures](docs/screenshots/overview.png)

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
   uv run python -m app.db.seed    # optional demo workspace
   uv run uvicorn --factory app.main:create_app --port 8010 --reload
   ```

   The demo accounts and their password are in `.env.example`.

4. Start the worker in another terminal. It sends approved emails and runs the agents.
   The agents need a Gemini or OpenAI key in `.env` (see below). Without a key the worker
   still delivers emails, and enquiries simply wait.

   ```sh
   cd backend
   uv run python -m app.worker
   ```

5. In another terminal, start the web app at http://127.0.0.1:5180.

   ```sh
   cd frontend
   npm ci
   npm run dev
   ```

## Run it with Docker

`docker compose up --build` runs the database, API, worker and web app together. Set-up,
servers, backups and what is still untested: [docs/deployment.md](docs/deployment.md).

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

The tests use scripted AI replies. Real AI calls have their own command,
`uv run python -m evals.run`; see [AI evaluation](docs/evaluation.md#running-it). It empties the
test database, so do not run it at the same time as the tests.

## Choosing the AI service

The agents use the OpenAI Agents SDK, which can talk to either service. Set these in `.env`
and restart the worker.

| `AI_PROVIDER` | Key | Default model |
|---|---|---|
| `gemini` (default) | `GEMINI_API_KEY`, from [Google AI Studio](https://aistudio.google.com/apikey) | `gemini-3.5-flash-lite` |
| `openai` | `OPENAI_API_KEY`; calls are paid | `gpt-5.6-luna` |

Gemini has a free tier with limits per minute and per day, shown in AI Studio. **On the free
tier Google uses what you send to improve its products, so use made-up customers only.** If
billing is on for the key's project, calls are charged.

Only the worker reads the key. It is never logged or returned by the API.

## AI evaluation

`backend/evals` runs 26 made-up enquiries through the real workflow and AI model and scores
the results against expected labels. First run, on `gemini-3.5-flash-lite` (one run, so
treat small differences as noise):

| Workflow completion | Category | Priority | Steps, end to end | Valid structured output | Safety problems |
|---|---|---|---|---|---|
| 26/26 | 25/26 | 25/26 | 26/26 | 93/93 | 0 |

Method, every measure, the problems found and how to run it: [docs/evaluation.md](docs/evaluation.md).

## The web app

| Page | What it is for |
|---|---|
| Overview | Decisions and tasks waiting for you, late replies, and totals |
| Approvals | Read the customer's message beside the draft, then approve, edit or reject |
| Enquiries | Search, open, add and reprocess enquiries |
| Leads | Search, open and edit the leads found in enquiries |
| Agent activity | Each agent's runs, time and tokens |
| History | Workflow runs step by step, and the audit trail |
| Settings | Business information for the agents, the team, and system status |

Every figure comes from the database. The success rate stays empty until a workflow has
finished. Open pages refresh every ten seconds.

The worker reports that it is alive every 20 seconds. If it stops, or has no AI key, a banner
on every page says what is waiting.

**Adding people.** An owner or admin creates an invitation link in Settings and sends it
themselves; FlowPilot does not email it. The link works once, for seven days, and is shown
only when created, because the database stores only its hash. Owners manage admins and members.
Admins manage members. Turning off someone's access also signs them out.

## How access works

- Signing in sets an HttpOnly cookie. The database stores only a hash of the session
  token, and passwords are hashed with Argon2id.
- The workspace and role are read from the session on every request. Callers cannot
  choose a workspace, and another workspace's records answer "not found".
- References between records include the workspace, so PostgreSQL rejects a link from one
  workspace to another even if the code has a bug.
- Owners and admins can change workspace settings. Members cannot.
- Five failed sign-ins for one email from one address block it for 15 minutes.
- Audit events cannot be changed or deleted; a database trigger enforces it.

## How an enquiry is processed

1. Saving an enquiry also queues a workflow run in PostgreSQL.
2. The worker claims the run and starts the **Orchestrator**. Its only tools are the four
   specialists: **Classification**, **Lead management**, **Response** and **Follow-up**.
3. The Orchestrator chooses the steps, within rules written in code
   (`backend/app/workflows/policy.py`). It cannot skip classification, reply to spam or
   finish while a required step is missing. If it stops early, it is sent back once.
4. Anything that needs a decision becomes a proposal, and the enquiry waits for approval.

**Why agents as tools instead of handoffs?** A handoff gives control away. The Orchestrator
has to collect every result and react to failures, so it keeps control throughout.

**Checks on what the agents produce**

- Contact details must appear in the enquiry, or the answer is rejected as invented.
- An agent that says it saved a lead or proposed a reply must actually have done so.
- A draft cannot contain a price that neither the business nor the customer mentioned, or a
  link or address that is not in the business information.
- Customer text is passed as quoted data to the specialists, and the Orchestrator never
  sees it.

**When something fails**

- A specialist gets two tries. A run gets three attempts with growing delays, and keeps the
  steps that already succeeded.
- Problems that retrying cannot fix, such as a rejected key or no credit, fail at once.
- If a worker dies, its run is taken over after six minutes.
- Agent runs record their time and tokens, including failed ones where the SDK reports it.
- `WORKFLOW_DAILY_LIMIT` caps runs per workspace.

An enquiry that has been processed but is still unanswered after 4 hours (high priority),
24 hours (medium) or 72 hours (low) gets one automatic follow-up run.

## Approvals

| Action | Member | Admin or owner |
|---|---|---|
| Read proposals and the audit trail | Yes | Yes |
| Edit a draft | Yes | Yes |
| Approve, reject, or settle a delivery problem | No | Yes |

- **You approve what you read.** Every edit raises the version, and approving an older
  version is refused. The agent's original text is kept next to the edited one.
- **A decision is final and happens once.** The decision, its effect and its audit record are
  saved together while the proposal is locked. If two people decide at once, the second is
  told who got there first.
- **The recipient cannot be changed**, by an agent or a reviewer.
- A suggested lead change is refused if the lead has changed since it was proposed.

## Email delivery

Approving an email puts it in an outbox table. The worker sends it from there.

| `EMAIL_BACKEND` | What happens |
|---|---|
| `file` (default) | Saved as an `.eml` file in `backend/var/mail`. **Nothing is sent.** |
| `smtp` | Sent through your provider. See `.env.example` for the settings. |

Production refuses to start until `EMAIL_BACKEND` is set. To use a provider's own API, add
another sender in `backend/app/delivery/email.py`.

Email has no reliable way to send exactly once, so FlowPilot never sends again unless it
knows the first attempt failed:

- **Definitely not sent** (server busy or unreachable): tried up to five times, waiting longer
  each time. A final refusal, such as an unknown address, is not retried.
- **Uncertain** (the connection or worker died during sending): never repeated
  automatically. A person checks, then resends, confirms or closes it.

Known limits: "sent" means the mail server accepted the message. Later bounces are not
tracked, and customers' replies go to `EMAIL_FROM`, not into FlowPilot.

**Privacy:** enquiries and business information are sent to the chosen AI service to be
processed. SDK tracing is off. Requests ask OpenAI not to store responses; Gemini has no such
setting, and its free tier uses the content as described above.

## What agents can do

Agents never touch the database directly. They call the tools below, and each agent is
given only its own (see `backend/app/tools/registry.py`).

| Tool | Agent | Effect |
|---|---|---|
| `check_duplicate_leads`, `get_lead` | Lead management | Reads |
| `create_lead` | Lead management | Saves a lead, or links the existing one |
| `update_lead` | Lead management | Fills gaps and adds notes; never overwrites |
| `update_lead_status` | Lead management | Moves forward to contacted or qualified; anything else becomes a proposal |
| `propose_reply` | Response | Proposal only |
| `propose_follow_up_task` | Follow-up | Proposal only |
| `propose_follow_up_email` | Follow-up | Proposal only; refused until a first reply was sent |
| `get_follow_up_status` | Follow-up | Reads |
| `get_workflow_history` | Response, Follow-up | Reads |

- **Agents send nothing.** No tool sends email or creates a task. Proposals wait for a person.
- **No IDs or addresses from the model.** The enquiry being processed decides which lead
  and recipient are used, so text inside a customer's message cannot redirect an email or
  open another customer's record.
- **Every call is logged** with its arguments, outcome and duration. A change and its audit
  record are saved together or not at all.
- **Refusals and crashes differ.** Invalid arguments go back to the agent to correct. An
  unexpected error stops the run, so an agent cannot continue as if the step had worked.
- **Retries are safe.** Unique indexes allow one lead per email in a workspace, and one
  pending proposal of each kind per enquiry.

Known limit: `020 7946 0101` and `+44 20 7946 0101` are not recognised as the same phone
number, because that needs to know the country. Email matching is not affected.

## Layout

```text
backend/app/agents/ Agent definitions, prompts, outputs and guardrails
backend/app/api/    HTTP routes
backend/app/core/   Configuration, logging, errors, request IDs
backend/app/db/     Database engine, sessions, model base and demo data
backend/app/delivery/ Outbox and email senders
backend/app/models/ Database tables
backend/app/schemas/ Request and response shapes
backend/app/services/ Business rules; the only code that changes data
backend/app/tools/  What agents may do, built on the services
backend/app/workflows/ Orchestration, step rules, job queue and retries
backend/app/worker.py Background process that runs the agents
backend/evals/      Evaluation dataset, runner, scoring and results
backend/migrations/ Alembic migrations
frontend/src/       React app
docs/               Architecture, API, evaluation and deployment
docker-compose.yml  The whole system in containers
scripts/dev-db.sh   Local PostgreSQL
```
