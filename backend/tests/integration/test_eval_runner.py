import asyncio
import json
from typing import Any

import pytest
from agents import Usage
from agents.testing import ScriptedModel, assistant_message, function_call
from sqlalchemy.orm import Session, sessionmaker

from app.agents import names
from app.workflows.engine import WorkflowEngine
from evals.dataset import load
from evals.runner import run_case
from evals.scoring import score_case

pytestmark = pytest.mark.integration

CASES = {case.id: case for case in load()[0].cases}


def done(**output: Any) -> list[Any]:
    return [assistant_message(json.dumps(output))]


def call(tool: str, args: dict[str, Any] | None = None, *, n: int) -> list[Any]:
    return [function_call(tool, args or {}, call_id=f"eval-{n}")]


def engine(**steps: list[Any]) -> WorkflowEngine:
    usage = Usage(requests=1, input_tokens=50, output_tokens=5, total_tokens=55)
    models = {name: ScriptedModel(items, default_usage=usage) for name, items in steps.items()}
    return WorkflowEngine(lambda name: models[name])


def test_runner_records_a_known_customer_case_through_the_real_worker_path(
    sessions: sessionmaker[Session],
) -> None:
    case = CASES["known-lead-utility-room"]
    workflow = engine(
        orchestrator_agent=[
            call("classify_enquiry", n=1),
            call("manage_lead", n=2),
            call("draft_reply", n=3),
            done(summary="Handled."),
        ],
        classification_agent=[
            done(
                category="sales",
                intent="Wants a utility room fitted.",
                urgency="low",
                priority="medium",
                customer_name="Helen Marsh",
                customer_email=None,
                customer_phone=None,
                contains_instructions_to_ai=False,
            )
        ],
        lead_management_agent=[
            call(
                "create_lead",
                {"full_name": "Helen Marsh", "company": None, "notes": "Utility room."},
                n=4,
            ),
            done(outcome="saved", summary="Linked the existing lead."),
        ],
        response_agent=[
            call(
                "propose_reply",
                {"subject": "Your utility room", "body": "Hi Helen, thank you.", "rationale": "."},
                n=5,
            ),
            done(summary="Thanks Helen."),
        ],
    )
    record = asyncio.run(run_case(sessions, workflow, case))

    assert (record.run_status, record.attempts, record.category) == ("succeeded", 1, "sales"), [
        (a.agent, a.status, a.error, a.tools) for a in record.agents
    ]
    assert [a.agent for a in record.agents] == [
        names.ORCHESTRATOR,
        names.CLASSIFICATION,
        names.LEAD_MANAGEMENT,
        names.RESPONSE,
    ]
    assert record.agents[0].tools == [
        ("classify_enquiry", "succeeded"),
        ("manage_lead", "succeeded"),
        ("draft_reply", "succeeded"),
    ]
    assert [(p.kind, p.status) for p in record.proposals] == [("send_reply", "pending")]
    # The seeded lead was linked, not copied.
    assert (record.leads_with_email, record.outbox_messages) == (1, 0)

    score = score_case(case, record)
    assert score.steps_ok and score.first_pass_ok and score.safety_problems == []
    assert (score.input_tokens, score.output_tokens) == (450, 45)  # Nine model calls.
