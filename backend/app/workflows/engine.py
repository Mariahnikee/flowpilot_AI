"""Runs the agents for one workflow."""

import asyncio
import json
import logging
import time
from datetime import UTC, datetime
from typing import Any

from agents import Agent, FunctionTool, ModelProvider, RunConfig, Runner, Tool, Usage
from agents.exceptions import AgentsException
from agents.tool_context import ToolContext

from app.agents import definitions, names
from app.agents.definitions import ModelFor, Specialist
from app.agents.outputs import AgentOutput, Classification
from app.models import Enquiry, RunKind, StepStatus, Workspace
from app.services.classification import save_classification
from app.tools.runner import NoArgs, log_tool_end, log_tool_start
from app.tools.scope import RunContext
from app.workflows.failures import MODEL_FAULTS, WorkflowIncomplete, describe_model_fault
from app.workflows.policy import Facts, Step, refusal, required_steps
from app.workflows.tracking import finish_agent_run, start_agent_run, successful_outputs

logger = logging.getLogger(__name__)

MAX_SPECIALIST_ATTEMPTS = 2
MAX_ORCHESTRATOR_PASSES = 2
MAX_TURNS = 10

SPECIALISTS: dict[Step, tuple[Specialist, str]] = {
    Step.CLASSIFY: (
        definitions.CLASSIFICATION,
        "Classify the enquiry and extract contact details. Returns the category and priority.",
    ),
    Step.LEAD: (
        definitions.LEAD_MANAGEMENT,
        "Create, link or update the customer's lead record.",
    ),
    Step.REPLY: (
        definitions.RESPONSE,
        "Draft a reply to the customer and submit it for approval.",
    ),
    Step.FOLLOW_UP: (
        definitions.FOLLOW_UP,
        "Decide on a follow-up task or email and submit it for approval.",
    ),
}


class WorkflowEngine:
    def __init__(self, model_for: ModelFor, provider: ModelProvider | None = None) -> None:
        self._model_for = model_for
        # Tracing would copy customer text to another service. Runs are logged here instead.
        self._run_config = RunConfig(tracing_disabled=True)
        if provider is not None:
            self._run_config.model_provider = provider

    async def process(self, context: RunContext, kind: RunKind) -> None:
        """Returns when every required step has succeeded. Raises otherwise."""
        if kind is RunKind.FOLLOW_UP:
            # One known step, so there is nothing to orchestrate.
            result = await self._delegate(context, Step.FOLLOW_UP)
            if not result["ok"]:
                raise WorkflowIncomplete([Step.FOLLOW_UP])
            return

        for _ in range(MAX_ORCHESTRATOR_PASSES):
            if not await asyncio.to_thread(_missing_steps, context):
                return
            await self._orchestrate(context)
        if missing := await asyncio.to_thread(_missing_steps, context):
            raise WorkflowIncomplete(missing)

    async def _orchestrate(self, context: RunContext) -> None:
        tools = [self._step_tool(step) for step in SPECIALISTS]
        agent = definitions.build_orchestrator(self._model_for(names.ORCHESTRATOR), tools)
        briefing = await asyncio.to_thread(_orchestrator_briefing, context)
        try:
            await self._run_tracked(context, agent, briefing)
        except MODEL_FAULTS:
            # Already recorded. What matters is whether the required steps succeeded,
            # which the caller checks next.
            logger.warning("orchestrator_fault", extra={"run_id": context.workflow_run_id})

    def _step_tool(self, step: Step) -> Tool:
        """A specialist, offered to the Orchestrator as a tool with no arguments."""

        async def invoke(ctx: ToolContext[RunContext], raw_args: str) -> str:
            context = ctx.context
            started = time.perf_counter()
            call_id = await asyncio.to_thread(
                log_tool_start,
                context,
                agent_name=names.ORCHESTRATOR,
                tool_name=step,
                raw_args=raw_args,
            )
            try:
                facts = await asyncio.to_thread(_facts, context)
                if reason := refusal(step, facts):
                    status = StepStatus.BLOCKED
                    result = _error("not_allowed", reason)
                else:
                    result = await self._delegate(context, step)
                    status = StepStatus.SUCCEEDED if result["ok"] else StepStatus.FAILED
            except Exception as exc:
                error = type(exc).__name__
                await asyncio.to_thread(
                    log_tool_end, context, call_id, started, StepStatus.FAILED, error=error
                )
                raise
            await asyncio.to_thread(log_tool_end, context, call_id, started, status, result=result)
            return json.dumps(result)

        return FunctionTool(
            name=step,
            description=SPECIALISTS[step][1],
            params_json_schema=NoArgs.model_json_schema(),
            on_invoke_tool=invoke,
        )

    async def _delegate(self, context: RunContext, step: Step) -> dict[str, Any]:
        """Runs a specialist, at most once successfully per workflow."""
        spec = SPECIALISTS[step][0]
        done = await asyncio.to_thread(_done, context)
        if spec.agent_name in done:
            return {"ok": True, "already_done": True, **done[spec.agent_name]}

        business, enquiry = await asyncio.to_thread(_specialist_input, context)
        agent = definitions.build_specialist(spec, self._model_for(spec.agent_name), business)
        for attempt in range(1, MAX_SPECIALIST_ATTEMPTS + 1):
            try:
                output = await self._run_tracked(context, agent, enquiry)
            except MODEL_FAULTS as exc:
                logger.warning(
                    "specialist_fault",
                    extra={
                        "run_id": context.workflow_run_id,
                        "agent": spec.agent_name,
                        "attempt": attempt,
                        "reason": describe_model_fault(exc),
                    },
                )
                continue
            result: dict[str, Any] = {"ok": True, **output.model_dump(mode="json")}
            if isinstance(output, Classification):
                # Classifying can discover contact details, which changes what comes next.
                facts = await asyncio.to_thread(_facts, context)
                result |= {"has_email": facts.has_email, "has_phone": facts.has_phone}
            return result
        return _error("step_failed", "This step failed. Do not try it again.")

    async def _run_tracked(
        self, context: RunContext, agent: Agent[RunContext], text: str
    ) -> AgentOutput:
        model = agent.model if isinstance(agent.model, str) else type(agent.model).__name__
        run_id = await asyncio.to_thread(start_agent_run, context, agent.name, model)
        started = time.perf_counter()
        try:
            result = await Runner.run(
                agent,
                text,
                context=context,
                max_turns=MAX_TURNS,
                run_config=self._run_config,
            )
            output = result.final_output_as(AgentOutput, raise_if_incorrect_type=True)
            if isinstance(output, Classification):
                await asyncio.to_thread(_save_classification, context, output)
        except Exception as exc:
            is_model_fault = isinstance(exc, MODEL_FAULTS)
            await asyncio.to_thread(
                finish_agent_run,
                context,
                run_id,
                StepStatus.FAILED,
                latency_ms=_elapsed_ms(started),
                usage=_usage_so_far(exc),
                error=describe_model_fault(exc) if is_model_fault else type(exc).__name__,
            )
            raise
        await asyncio.to_thread(
            finish_agent_run,
            context,
            run_id,
            StepStatus.SUCCEEDED,
            latency_ms=_elapsed_ms(started),
            usage=result.context_wrapper.usage,
            output=output.model_dump(mode="json"),
        )
        return output


def _error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _usage_so_far(exc: Exception) -> Usage | None:
    """Failed runs cost tokens too, so count them when the SDK reports them."""
    details = exc.run_data if isinstance(exc, AgentsException) else None
    return details.context_wrapper.usage if details else None


# Database reads and writes. The engine calls these in a thread.


def _done(context: RunContext) -> dict[str, dict[str, Any]]:
    with context.sessions() as db:
        return successful_outputs(db, context.workflow_run_id)


def _facts(context: RunContext) -> Facts:
    classified = names.CLASSIFICATION in _done(context)
    with context.sessions() as db:
        enquiry = db.get_one(Enquiry, context.enquiry_id)
        return Facts(
            category=enquiry.category if classified else None,
            priority=enquiry.priority if classified else None,
            has_email=bool(enquiry.customer_email),
            has_phone=bool(enquiry.customer_phone),
        )


def _missing_steps(context: RunContext) -> list[str]:
    done = _done(context)
    return sorted(
        step
        for step in required_steps(_facts(context))
        if SPECIALISTS[step][0].agent_name not in done
    )


def _orchestrator_briefing(context: RunContext) -> str:
    """Leaves the customer's own words out: the Orchestrator does not need them."""
    done, facts = _done(context), _facts(context)
    return json.dumps(
        {
            "task": "Handle this enquiry.",
            "already_done": [
                step for step, (spec, _) in SPECIALISTS.items() if spec.agent_name in done
            ],
            "still_required": _missing_steps(context),
            "category": facts.category,
            "priority": facts.priority,
            "has_email": facts.has_email,
            "has_phone": facts.has_phone,
        }
    )


def _specialist_input(context: RunContext) -> tuple[str, str]:
    """Returns (business context for the instructions, enquiry for the input)."""
    with context.sessions() as db:
        enquiry = db.get_one(Enquiry, context.enquiry_id)
        workspace = db.get_one(Workspace, context.workspace_id)
        business = (
            f"Business name: {workspace.name}\n"
            f"Business information:\n{workspace.business_instructions or '(none given)'}"
        )
        classification = {
            "category": enquiry.category,
            "urgency": enquiry.urgency,
            "priority": enquiry.priority,
        }
        # JSON quoting keeps customer text from posing as the end of the enquiry.
        text = json.dumps(
            {
                "today": datetime.now(UTC).date().isoformat(),
                "customer_enquiry": {
                    "received_at": enquiry.created_at.isoformat(),
                    "channel": enquiry.channel,
                    "name": enquiry.customer_name,
                    "email": enquiry.customer_email,
                    "phone": enquiry.customer_phone,
                    "subject": enquiry.subject,
                    "message": enquiry.body,
                },
                "classification": classification if enquiry.category else None,
            },
            ensure_ascii=False,
        )
        return business, text


def _save_classification(context: RunContext, output: Classification) -> None:
    with context.sessions() as db:
        save_classification(
            db,
            db.get_one(Enquiry, context.enquiry_id, with_for_update=True),
            category=output.category,
            intent=output.intent,
            urgency=output.urgency,
            priority=output.priority,
            contact={
                "customer_name": output.customer_name,
                "customer_email": output.customer_email,
                "customer_phone": output.customer_phone,
            },
            agent_name=names.CLASSIFICATION,
        )
        db.commit()
