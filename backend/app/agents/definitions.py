from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from agents import Agent, Model, OutputGuardrail, Tool
from agents.models import get_default_model_settings

from app.agents import guardrails, names, outputs, prompts
from app.agents.provider import store_setting
from app.tools.registry import TOOLS_BY_AGENT
from app.tools.scope import RunContext

# Picks the model for an agent by name. Tests return a scripted model instead.
ModelFor = Callable[[str], str | Model]


@dataclass(frozen=True)
class Specialist:
    agent_name: str
    prompt: str
    output_type: type[outputs.AgentOutput]
    guardrail: OutputGuardrail[RunContext]


CLASSIFICATION = Specialist(
    names.CLASSIFICATION,
    prompts.CLASSIFICATION,
    outputs.Classification,
    guardrails.details_are_grounded,
)
LEAD_MANAGEMENT = Specialist(
    names.LEAD_MANAGEMENT,
    prompts.LEAD_MANAGEMENT,
    outputs.LeadResult,
    guardrails.lead_was_saved,
)
RESPONSE = Specialist(
    names.RESPONSE, prompts.RESPONSE, outputs.ResponseResult, guardrails.reply_was_proposed
)
FOLLOW_UP = Specialist(
    names.FOLLOW_UP, prompts.FOLLOW_UP, outputs.FollowUpResult, guardrails.follow_up_was_proposed
)


def build_specialist(
    spec: Specialist, model: str | Model, business_context: str
) -> Agent[RunContext]:
    return _build(
        name=spec.agent_name,
        instructions=f"{spec.prompt.strip()}\n\n{business_context}",
        model=model,
        tools=[tool.for_sdk() for tool in TOOLS_BY_AGENT.get(spec.agent_name, ())],
        output_type=spec.output_type,
        output_guardrails=[spec.guardrail],
    )


def build_orchestrator(model: str | Model, tools: Sequence[Tool]) -> Agent[RunContext]:
    return _build(
        name=names.ORCHESTRATOR,
        instructions=prompts.ORCHESTRATOR.strip(),
        model=model,
        tools=list(tools),
        output_type=outputs.WorkflowSummary,
        output_guardrails=[],
    )


def _build(
    *,
    name: str,
    instructions: str,
    model: str | Model,
    tools: list[Tool],
    output_type: type[outputs.AgentOutput],
    output_guardrails: list[OutputGuardrail[RunContext]],
) -> Agent[RunContext]:
    defaults = get_default_model_settings(model if isinstance(model, str) else None)
    return Agent[RunContext](
        name=name,
        instructions=instructions,
        model=model,
        model_settings=replace(
            defaults,
            store=store_setting(model) if isinstance(model, str) else False,
            parallel_tool_calls=False if tools else None,
        ),
        tools=tools,
        output_type=output_type,
        output_guardrails=output_guardrails,
    )
