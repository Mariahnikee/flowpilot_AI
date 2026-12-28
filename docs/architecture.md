# Architecture

How FlowPilot is put together, and why. What each rule means for users is in the
[README](../README.md); this page is for people reading or changing the code.

## The parts

```mermaid
flowchart LR
    browser["Web app<br/>React"]
    subgraph backend["Backend, one Python codebase"]
        api["API<br/>FastAPI"]
        worker["Worker"]
    end
    db[("PostgreSQL<br/>data, job queue, outbox")]
    ai["AI service<br/>Gemini or OpenAI"]
    mail["Email<br/>SMTP, or local files"]

    browser -->|"/api, session cookie"| api
    api --> db
    worker -->|"claims runs and approved emails"| db
    worker -->|"only the worker has the key"| ai
    worker -->|"approved emails only"| mail
```

The API never calls the AI service or sends email. It saves what should happen, and the
worker does it. So a page never waits for a model, and nothing is lost if a service is down.

## The agents

```mermaid
flowchart TD
    run["Workflow run"] --> orchestrator["Orchestrator<br/>chooses the steps"]
    orchestrator <-->|"asks for a step"| policy{"Step rules<br/>policy.py"}
    policy -->|"always first"| classification["Classification<br/>category, priority, contact details"]
    policy --> lead["Lead management<br/>find, create, update"]
    policy --> response["Response<br/>draft the reply"]
    policy --> followup["Follow-up<br/>suggest a task or email"]
    lead --> tools["Tools<br/>validate, check, log"]
    response --> tools
    followup --> tools
    tools -->|"small lead changes"| data[("Leads")]
    tools -->|"everything else"| proposal["Proposal<br/>waits for a person"]
```

Four things limit what a model can do, and none of them relies on the prompt:

1. **Step rules** decide which specialists may run and which must
   (`workflows/policy.py`). If a required step is missing the run is not finished.
2. **Tools** are the only way to touch data. The workspace, enquiry and recipient come from
   the run, never from the model (`tools/scope.py`).
3. **Structured outputs** must fit a schema (`agents/outputs.py`).
4. **Guardrails** compare an agent's answer with the database, for example whether it
   really saved the lead it says it saved (`agents/guardrails.py`).

## From proposal to sent email

```mermaid
sequenceDiagram
    actor Person
    participant API
    participant DB as PostgreSQL
    participant Worker
    participant Mail as Mail server

    Worker->>DB: Response agent saves a proposal
    Person->>API: Approve version 2
    API->>DB: Lock the proposal and check its version and state
    API->>DB: Save decision, outbox message and audit event together
    API-->>Person: Approved
    Worker->>DB: Claim the message
    Worker->>Mail: Send
    alt Accepted
        Worker->>DB: Sent
    else Certainly not sent
        Worker->>DB: Try again later
    else Unknown
        Worker->>DB: A person decides
    end
```

Approving twice cannot send twice: the second request finds the proposal already decided,
and the database allows one outbox message per proposal.

## The backend's layers

```mermaid
flowchart TD
    routes["api/<br/>HTTP, sign-in, roles"] --> services["services/<br/>business rules"]
    worker["worker.py"] --> workflows["workflows/<br/>queue, engine, step rules"]
    worker --> delivery["delivery/<br/>outbox, email senders"]
    workflows --> agents["agents/<br/>prompts, outputs, guardrails"]
    agents --> tools["tools/<br/>what agents may do"]
    tools --> services
    services --> models[("models/<br/>tables")]
```

People and agents go through the same services, so a rule such as "one lead per email
address" is written once and holds for both.

## The data

| Area | Tables |
|---|---|
| People and access | `users`, `workspaces`, `memberships`, `invitations`, `auth_sessions`, `login_failures` |
| Customers | `enquiries`, `leads`, `follow_up_tasks` |
| What the agents did | `workflow_runs`, `agent_runs`, `tool_calls` |
| Decisions and effects | `proposals`, `outbox_messages`, `audit_events` |
| System | `worker_heartbeats` |

Each customer's business is a workspace. Its records carry a `workspace_id`, and links between
them include it, so PostgreSQL itself refuses a link across workspaces.

## Main decisions

| Decision | Why | What it costs |
|---|---|---|
| Agents as tools, not handoffs | The Orchestrator must collect results and handle failures. A handoff would give control away | One extra model call per step |
| Rules in code around the Orchestrator | In the evaluation it chose wrong steps on 3 of the 17 first passes judged. All 26 enquiries still ended correctly | Less freedom for the model |
| Job queue in PostgreSQL, not Redis and Celery | An enquiry and its job are saved together, so neither can exist alone. One less service to run | The worker checks every two seconds. Very high volumes would need a real queue |
| An outbox for email | Approval and sending cannot be one transaction. The outbox records exactly how far each email got | An uncertain send needs a person |
| Proposals as data | The reviewer approves the exact text that will be sent, and the agent's original is kept | An agent never sees the decision in the same run |
| Session cookie, not tokens in the browser | Script on the page cannot read it, and access can be ended at once | One database lookup per request |
| Gemini through its OpenAI-compatible address | One code path for both services, and Gemini has a free tier | Only features that both support |

## Known limits

- One business per account; there is no switching between workspaces.
- Enquiries are typed in or sent to the API by a signed-in user. There is no mailbox
  connection or public web form yet.
- Customers' answers to emails do not come back into FlowPilot.
- Prices, links and contact details in drafts are checked by code. Other wrong statements are
  not, which is what the human review is for.
