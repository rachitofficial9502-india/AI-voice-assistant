"""Tests for Phase 2 multi-provider LLM architecture."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from backend import config
from backend.services.llm.base import LLMError, LLMMessage
from backend.services.llm.factory import create_llm_provider
from backend.services.llm.gemini_provider import GeminiProvider
from backend.services.llm.groq_provider import GroqProvider
from backend.services.llm.ollama_provider import OllamaProvider
from backend.services.llm.openai_provider import OpenAIProvider

SAMPLE_TOOLS = [
    {
        "name": "get_current_datetime",
        "description": "Get the current date and time.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    }
]


def test_factory_switches_providers(monkeypatch):
    monkeypatch.setattr(config, "AI_PROVIDER", "ollama")
    assert isinstance(create_llm_provider(), OllamaProvider)

    monkeypatch.setattr(config, "AI_PROVIDER", "openai")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    assert isinstance(create_llm_provider(), OpenAIProvider)

    monkeypatch.setattr(config, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    assert isinstance(create_llm_provider(), GeminiProvider)

    monkeypatch.setattr(config, "AI_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    assert isinstance(create_llm_provider(), GroqProvider)

    monkeypatch.setattr(config, "AI_PROVIDER", "unknown")
    with pytest.raises(LLMError):
        create_llm_provider()


@pytest.mark.asyncio
async def test_ollama_provider_chat_and_tool_call():
    provider = OllamaProvider(model="phi", base_url="http://localhost:11434")
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.raise_for_status = MagicMock()
    fake_resp.json.return_value = {
        "message": {
            "content": "",
            "tool_calls": [{"function": {"name": "get_current_datetime", "arguments": {}}}],
        }
    }
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = fake_resp

    with patch("backend.services.llm.ollama_provider.httpx.AsyncClient", return_value=mock_client):
        res = await provider.chat([LLMMessage(role="user", content="What time is it?")], SAMPLE_TOOLS)

    assert res.provider == "ollama"
    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == "get_current_datetime"


@pytest.mark.asyncio
async def test_openai_and_groq_providers_normalize_responses():
    fake_choice = SimpleNamespace(
        message=SimpleNamespace(
            content="Hello from cloud!",
            tool_calls=[
                SimpleNamespace(
                    id="call_1",
                    function=SimpleNamespace(
                        name="get_current_datetime", arguments="{}"
                    ),
                )
            ],
        )
    )
    fake_completion = SimpleNamespace(choices=[fake_choice])

    for cls in (OpenAIProvider, GroqProvider):
        p = cls(model="test-model", api_key="test-key")
        p.client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    create=AsyncMock(return_value=fake_completion)
                )
            )
        )
        res = await p.chat([LLMMessage(role="user", content="Hi")], SAMPLE_TOOLS)
        assert res.content == "Hello from cloud!"
        assert res.tool_calls[0].name == "get_current_datetime"
        assert res.tool_calls[0].arguments == {}


@pytest.mark.asyncio
async def test_gemini_provider_normalizes_response():
    p = GeminiProvider(model="gemini-2.5-flash", api_key="test-key")
    fake_response = SimpleNamespace(
        text="Checking the time.",
        function_calls=[
            SimpleNamespace(id="g1", name="get_current_datetime", args={})
        ],
    )
    p.client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(return_value=fake_response)
            )
        )
    )
    res = await p.chat(
        [
            LLMMessage(role="system", content="Be concise."),
            LLMMessage(role="user", content="Time?"),
        ],
        SAMPLE_TOOLS,
    )
    assert res.provider == "gemini"
    assert res.content == "Checking the time."
    assert res.tool_calls[0].name == "get_current_datetime"
