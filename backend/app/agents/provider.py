"""Connects the agents to an AI service. The only place that knows how services differ."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from agents import ModelProvider, OpenAIProvider
from openai import AsyncOpenAI

from app.core.config import AiConnection, AiProvider

# Google's endpoint that accepts requests in OpenAI's Chat Completions format.
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


@asynccontextmanager
async def connect(connection: AiConnection) -> AsyncIterator[ModelProvider]:
    is_gemini = connection.provider is AiProvider.GEMINI
    async with AsyncOpenAI(
        api_key=connection.key.get_secret_value(),
        # Set for both, so an OPENAI_BASE_URL variable cannot redirect customer text.
        base_url=GEMINI_URL if is_gemini else "https://api.openai.com/v1",
        timeout=60,
        max_retries=2,
    ) as client:
        yield OpenAIProvider(openai_client=client, use_responses=not is_gemini)


def store_setting(model: str) -> bool | None:
    """False asks OpenAI not to keep customer text. Gemini rejects requests that mention it."""
    return None if model.startswith("gemini") else False
