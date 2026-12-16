"""Turns any exception into what happened, whether to retry, and what is safe to show."""

from dataclasses import dataclass

import openai
from agents.exceptions import (
    MaxTurnsExceeded,
    ModelBehaviorError,
    ModelRefusalError,
    OutputGuardrailTripwireTriggered,
)
from sqlalchemy.exc import OperationalError


@dataclass(frozen=True)
class Failure:
    code: str
    message: str  # Shown to users, so never the raw exception text.
    retryable: bool


class WorkflowIncomplete(Exception):
    """The agents finished, but a required step did not succeed."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__(", ".join(missing))
        self.missing = missing


# The model answered badly. Asking again may help; the rest of the system is healthy.
MODEL_FAULTS = (
    ModelBehaviorError,
    MaxTurnsExceeded,
    ModelRefusalError,
    OutputGuardrailTripwireTriggered,
)

_INTERNAL = Failure("internal_error", "Something went wrong while processing this enquiry.", True)

_KEY_REFUSED = Failure("ai_access", "The AI service did not accept the key.", False)


def _chain(exc: BaseException) -> list[BaseException]:
    """The exception and its causes. The SDK wraps errors raised inside tools."""
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in chain:
        chain.append(current)
        current = current.__cause__
    return chain


def describe_failure(exc: BaseException) -> Failure:
    """Goes by the outermost error it recognises, so a wrapped cause is still found."""
    for error in _chain(exc):
        match error:
            case openai.RateLimitError(code="insufficient_quota"):
                return Failure("ai_quota", "The AI account has no credit left.", False)
            case openai.RateLimitError():
                return Failure("ai_rate_limited", "The AI service is busy.", True)
            case openai.AuthenticationError() | openai.PermissionDeniedError():
                return _KEY_REFUSED
            case openai.BadRequestError() if "valid API key" in str(error.body):
                return _KEY_REFUSED  # Gemini reports a bad key as a bad request.
            case openai.BadRequestError() | openai.NotFoundError():
                return Failure("ai_rejected", "The AI service rejected the request.", False)
            case openai.APIError():
                return Failure("ai_unavailable", "The AI service could not be reached.", True)
            case OperationalError():
                return Failure("database_unavailable", "The database was unavailable.", True)
            case TimeoutError():
                return Failure("timed_out", "Processing took too long.", True)
            case WorkflowIncomplete(missing=missing):
                steps = ", ".join(missing).replace("_", " ")
                return Failure("incomplete", f"These steps did not succeed: {steps}.", True)
    return _INTERNAL


def describe_model_fault(exc: Exception) -> str:
    """A short reason for the agent run record, without model or customer text."""
    if isinstance(exc, OutputGuardrailTripwireTriggered):
        result = exc.guardrail_result
        return f"{result.guardrail.get_name()}: {result.output.output_info}"
    return type(exc).__name__
