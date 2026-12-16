import asyncio

import httpx2
import openai
import pytest
from agents import OpenAIChatCompletionsModel, OpenAIResponsesModel

from app.agents import definitions
from app.agents.provider import GEMINI_URL, connect
from app.core.config import AiProvider, Settings
from app.workflows.failures import describe_failure


def settings(monkeypatch: pytest.MonkeyPatch, **values: str) -> Settings:
    for name in ("AI_PROVIDER", "OPENAI_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


def test_agents_stay_off_without_the_chosen_providers_key(monkeypatch: pytest.MonkeyPatch) -> None:
    assert settings(monkeypatch).ai is None
    assert settings(monkeypatch, GEMINI_API_KEY="  ").ai is None
    # A key for the other service must not be used, or sent to the wrong company.
    assert settings(monkeypatch, AI_PROVIDER="gemini", OPENAI_API_KEY="other").ai is None


def test_the_key_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    config = settings(monkeypatch, GEMINI_API_KEY="very-secret")
    assert config.ai is not None
    assert "very-secret" not in repr(config) + repr(config.ai)


@pytest.mark.parametrize(
    ("provider", "url", "kind"),
    [
        ("gemini", GEMINI_URL, OpenAIChatCompletionsModel),
        ("openai", "https://api.openai.com/v1/", OpenAIResponsesModel),
    ],
)
def test_each_key_goes_only_to_its_own_service(
    monkeypatch: pytest.MonkeyPatch, provider: str, url: str, kind: type
) -> None:
    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.test")
    ai = settings(
        monkeypatch, AI_PROVIDER=provider, OPENAI_API_KEY="openai-key", GEMINI_API_KEY="gemini-key"
    ).ai
    assert ai is not None
    assert ai.provider is AiProvider(provider)

    async def look_at_client() -> None:
        async with connect(ai) as models:
            model = models.get_model(ai.model)
            assert isinstance(model, OpenAIChatCompletionsModel | OpenAIResponsesModel)
            assert isinstance(model, kind)
            client = model._client
            assert (str(client.base_url), client.api_key) == (url, f"{provider}-key")

    asyncio.run(look_at_client())


def test_only_openai_is_asked_not_to_store_requests() -> None:
    def store(model: str) -> bool | None:
        return definitions.build_orchestrator(model, []).model_settings.store

    assert store("gpt-5.6-luna") is False
    assert store("gemini-3.8-flash") is None


def bad_request(body: object) -> openai.BadRequestError:
    response = httpx2.Response(400, request=httpx2.Request("POST", "https://api.test"))
    return openai.BadRequestError("secret detail", response=response, body=body)


def test_gemini_reports_a_bad_key_as_a_bad_request() -> None:
    # Copied from a real answer to a made-up key.
    body = [{"error": {"code": 400, "message": "Please pass a valid API key"}}]
    assert describe_failure(bad_request(body)).code == "ai_access"
    other = [{"error": {"code": 400, "message": 'Unknown name "store": Cannot find field.'}}]
    assert describe_failure(bad_request(other)).code == "ai_rejected"
