"""Runs every agent tool call the same way: check, log, execute, record the outcome."""

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from agents import FunctionTool
from agents.tool_context import ToolContext
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AgentRun, Enquiry, StepStatus, ToolCall, WorkflowRun
from app.tools.scope import RunContext, ToolScope

logger = logging.getLogger(__name__)


class ToolArgs(BaseModel):
    """Arguments the model fills in. Unknown arguments are rejected, not ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoArgs(ToolArgs):
    pass


class ToolRefusal(Exception):
    """An expected "no". The model is told why, so it can correct itself or move on.

    `blocked` marks refusals that enforce a rule, as opposed to ordinary problems.
    """

    def __init__(self, code: str, message: str, *, blocked: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.blocked = blocked


@dataclass(frozen=True)
class AgentTool[Args: ToolArgs]:
    name: str
    description: str
    args_type: type[Args]
    handler: Callable[[ToolScope, Args], dict[str, Any]]

    def for_sdk(self) -> FunctionTool:
        async def invoke(ctx: ToolContext[RunContext], raw_args: str) -> str:
            if ctx.agent is None:
                raise RuntimeError("The SDK did not say which agent is calling")
            # Database work is synchronous, so keep it off the event loop.
            result = await asyncio.to_thread(
                self.run, ctx.context, agent_name=ctx.agent.name, raw_args=raw_args
            )
            return json.dumps(result)

        return FunctionTool(
            name=self.name,
            description=self.description,
            params_json_schema=_without_patterns(self.args_type.model_json_schema()),
            on_invoke_tool=invoke,
            strict_json_schema=True,
        )

    def run(self, context: RunContext, *, agent_name: str, raw_args: str) -> dict[str, Any]:
        """Returns a result or a refusal for the model. Any other failure is raised.

        An unexpected error stops the run instead of reaching the model, which could
        otherwise carry on as if the step had worked. The worker then retries the run.
        """
        started = time.perf_counter()
        call_id = log_tool_start(
            context, agent_name=agent_name, tool_name=self.name, raw_args=raw_args
        )
        try:
            with context.sessions() as db:
                result = self.handler(
                    self._open_scope(db, context, agent_name), self._parse(raw_args)
                )
                # The change and the record of its success commit together.
                _log_end(db, call_id, started, StepStatus.SUCCEEDED, result=result)
                db.commit()
                return {"ok": True, **result}
        except ToolRefusal as refusal:
            status = StepStatus.BLOCKED if refusal.blocked else StepStatus.FAILED
            error = f"{refusal.code}: {refusal.message}"
            log_tool_end(context, call_id, started, status, error=error)
            return {"ok": False, "error": {"code": refusal.code, "message": refusal.message}}
        except Exception as exc:
            logger.exception("tool_crashed", extra={"tool": self.name, "tool_call_id": call_id})
            # The type only: the message can contain SQL parameters with customer data.
            log_tool_end(context, call_id, started, StepStatus.FAILED, error=type(exc).__name__)
            raise

    def _parse(self, raw_args: str) -> Args:
        try:
            return self.args_type.model_validate_json(raw_args or "{}")
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, error['loc'])) or 'arguments'}: {error['msg']}"
                for error in exc.errors()
            )
            raise ToolRefusal("invalid_arguments", problems) from exc

    @staticmethod
    def _open_scope(db: Session, context: RunContext, agent_name: str) -> ToolScope:
        # Joining the run proves that workspace, enquiry and run belong together.
        enquiry = db.scalars(
            select(Enquiry)
            .join(WorkflowRun, WorkflowRun.enquiry_id == Enquiry.id)
            .where(
                Enquiry.id == context.enquiry_id,
                Enquiry.workspace_id == context.workspace_id,
                WorkflowRun.id == context.workflow_run_id,
            )
            .with_for_update(of=Enquiry)
        ).one()
        return ToolScope(db, enquiry, context.workflow_run_id, agent_name)


def log_tool_start(context: RunContext, *, agent_name: str, tool_name: str, raw_args: str) -> UUID:
    # A missing agent run raises here: a tool call that cannot be logged must not run.
    agent_run_id = context.agent_run_ids[agent_name]
    with context.sessions() as db:
        agent_run = db.get_one(AgentRun, agent_run_id)
        call = ToolCall(
            workspace_id=agent_run.workspace_id,
            agent_run_id=agent_run_id,
            tool_name=tool_name,
            arguments=_loggable(raw_args),
        )
        db.add(call)
        db.commit()
        return call.id


def log_tool_end(
    context: RunContext,
    call_id: UUID,
    started: float,
    status: StepStatus,
    *,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    with context.sessions() as db:
        _log_end(db, call_id, started, status, result=result, error=error)
        db.commit()


def _log_end(
    db: Session,
    call_id: UUID,
    started: float,
    status: StepStatus,
    *,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    db.execute(
        update(ToolCall)
        .where(ToolCall.id == call_id)
        .values(
            status=status,
            result=result,
            error_message=error,
            latency_ms=round((time.perf_counter() - started) * 1000),
        )
    )


def _loggable(raw_args: str) -> dict[str, Any]:
    """Keeps invalid arguments too: they show what the model tried to do."""
    # PostgreSQL JSON cannot store NUL, in raw or escaped form.
    cleaned = raw_args.replace("\x00", "").replace("\\u0000", "")
    try:
        parsed = json.loads(cleaned or "{}")
    except json.JSONDecodeError:
        parsed = None
    return parsed if isinstance(parsed, dict) else {"unparsed": cleaned[:2000]}


def _without_patterns(schema: Any) -> Any:
    """Drops regex rules from the schema the model sees. `_parse` still enforces them."""
    if isinstance(schema, dict):
        return {
            key: _without_patterns(value)
            for key, value in schema.items()
            if not (key == "pattern" and isinstance(value, str))
        }
    return [_without_patterns(item) for item in schema] if isinstance(schema, list) else schema
