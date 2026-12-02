import httpx
import pytest
from openai import AsyncOpenAI

from riskdesk.config import DEFAULT_OPENAI_BASE_URL, Settings


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        (None, DEFAULT_OPENAI_BASE_URL),
        ("", DEFAULT_OPENAI_BASE_URL),
        ("   ", DEFAULT_OPENAI_BASE_URL),
        (" https://school.example/v1 ", "https://school.example/v1"),
    ],
)
async def test_provider_url_survives_real_sdk_environment_handling(monkeypatch, configured, expected):
    if configured is None:
        monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    else:
        monkeypatch.setenv("OPENAI_BASE_URL", configured)
    config = Settings(openai_api_key="nonsecret-test-key")
    requested = []

    def respond(request):
        requested.append(str(request.url))
        return httpx.Response(
            200,
            json={"id": "test-model", "object": "model", "created": 0, "owned_by": "test"},
        )

    # Exercise SDK URL resolution, not a replacement constructor. MockTransport
    # prevents all external requests while the original environment stays set.
    async with AsyncOpenAI(
        api_key=config.openai_api_key,
        base_url=config.openai_base_url,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond)),
    ) as client:
        model = await client.models.retrieve("test-model")
    assert model.id == "test-model"
    assert requested == [expected + "/models/test-model"]
