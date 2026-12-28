# API

The web app uses this JSON API under `/api`. Every field and value is listed in the
interactive docs at <http://127.0.0.1:8010/api/docs> while the API runs in development mode.
Production does not publish them.

## Basics

- **Signing in** (`POST /api/auth/login`) sets an HttpOnly cookie, valid for seven days. Send
  it with every request. It fixes the workspace, so no request names one.
- **Lists** return `{"items": [...], "total": 12}`. Page with `limit` (1 to 100) and `offset`.
- **Unknown fields are refused**, so a misspelt field is never silently ignored.
- **Requests from other sites are refused.** Browsers' `Origin` must match `Host`.
- **Request IDs:** each response has an `X-Request-ID` that also appears in the logs.

Every error has the same shape. `code` is stable, `message` can be shown to users, and
`details` names the fields when input is invalid.

```json
{
  "error": {
    "code": "proposal_changed",
    "message": "...",
    "request_id": "...",
    "details": []
  }
}
```

| Status | Meaning |
|---|---|
| 401 | Not signed in, or wrong email or password |
| 403 | Your role does not allow it, or the request came from another site |
| 404 | Not found, or it belongs to another workspace |
| 409 | Conflicts with the current state, for example already decided |
| 422 | Invalid input |
| 429 | Too many failed sign-ins |
| 503 | The database is unreachable |

## Routes

"Any" means any signed-in member. "Admin" means an admin or owner.

### Accounts

| Route | Who | What it does |
|---|---|---|
| `POST /api/auth/register` | Public | Creates an account and a workspace, and signs in |
| `POST /api/auth/login` | Public | Signs in |
| `POST /api/auth/logout` | Public | Ends the session |
| `GET /api/auth/me` | Any | The user, workspace and role |
| `POST /api/auth/invitation` | Public | Shows who an invitation is for, given its token |
| `POST /api/auth/accept-invitation` | Public | Creates the invited account and signs in |

### Workspace and team

| Route | Who | What it does |
|---|---|---|
| `GET /api/workspace` | Any | Name and the business information given to the agents |
| `PATCH /api/workspace` | Admin | Changes them |
| `GET /api/workspace/members` | Any | The team |
| `PATCH /api/workspace/members/{user_id}` | Admin | Changes a role, or turns access off or on |
| `GET /api/workspace/invitations` | Admin | Open invitations |
| `POST /api/workspace/invitations` | Admin | Creates one. The only response that contains its token |
| `DELETE /api/workspace/invitations/{invitation_id}` | Admin | Cancels one |

### Enquiries, leads and tasks

| Route | Who | What it does |
|---|---|---|
| `POST /api/enquiries` | Any | Saves an enquiry and queues it for the agents |
| `GET /api/enquiries` | Any | Lists; filter by `status`, `search`, `lead_id` |
| `GET /api/enquiries/{enquiry_id}` | Any | One enquiry |
| `POST /api/enquiries/{enquiry_id}/process` | Any | Runs the agents again on a failed or finished enquiry |
| `GET /api/leads` | Any | Lists; filter by `status`, `search` |
| `GET /api/leads/{lead_id}` | Any | One lead |
| `PATCH /api/leads/{lead_id}` | Any | Edits a lead |
| `GET /api/tasks` | Any | Lists; filter by `status`, `enquiry_id`, `lead_id` |
| `PATCH /api/tasks/{task_id}` | Any | Marks a task done or open |

### Approvals

| Route | Who | What it does |
|---|---|---|
| `GET /api/proposals` | Any | Lists; filter by `status`, `enquiry_id` |
| `GET /api/proposals/{proposal_id}` | Any | One proposal, with the customer's message |
| `PATCH /api/proposals/{proposal_id}` | Any | Edits a waiting proposal and raises its version |
| `POST /api/proposals/{proposal_id}/approve` | Admin | Approves the version named, and carries it out |
| `POST /api/proposals/{proposal_id}/reject` | Admin | Rejects it, with an optional `note` |
| `POST /api/proposals/{proposal_id}/delivery` | Admin | Settles an email that failed or may have been sent |

Editing, approving and rejecting need the `version` you read. If someone edited the proposal
since, the answer is 409 `proposal_changed`. If it was already decided, 409 `already_decided`.
So repeating a request never carries out an action twice.

For `delivery`, `action` is `resend`, `confirm_sent` or `dismiss`.

### Monitoring

| Route | Who | What it does |
|---|---|---|
| `GET /api/overview` | Any | The dashboard's figures |
| `GET /api/worker-status` | Any | Whether a worker is running, its AI model and email mode |
| `GET /api/workflow-runs` | Any | Lists; filter by `status`, `enquiry_id` |
| `GET /api/workflow-runs/{run_id}` | Any | One run with its agents and tool calls |
| `GET /api/agent-runs` | Any | Lists; filter by `agent_name`, `status` |
| `GET /api/agent-summary` | Any | Totals, time and tokens per agent |
| `GET /api/audit-events` | Any | Who did what and when; filter by `entity_type`, `entity_id` |
| `GET /api/health/live` | Public | 200 while the process runs |
| `GET /api/health/ready` | Public | 200 when the database is reachable, otherwise 503 |

## Example: from enquiry to approval

With the API running in development mode and the demo data added. The password is
`SEED_USER_PASSWORD` in `.env`.

```sh
API=http://127.0.0.1:8010/api
read -rs PASSWORD

curl -c cookies.txt -H 'Content-Type: application/json' $API/auth/login \
  -d "{\"email\": \"owner@example.com\", \"password\": \"$PASSWORD\"}"

curl -b cookies.txt -H 'Content-Type: application/json' $API/enquiries \
  -d '{"subject": "New bathroom", "body": "Do you fit walk-in showers?", "customer_email": "sam@example.com"}'

# When the worker has processed it:
curl -b cookies.txt "$API/proposals?status=pending"
curl -b cookies.txt -H 'Content-Type: application/json' $API/proposals/PROPOSAL_ID/approve \
  -d '{"version": 1}'
```
