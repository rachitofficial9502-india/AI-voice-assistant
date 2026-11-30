"""Tests for tools, security validation, conversation manager, and API routes."""

from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import pytest

from backend.main import app
from backend.services.conversation import ConversationManager
from backend.services.llm.base import BaseLLMProvider, LLMMessage, LLMResponse, ToolCall
from backend.tools import tool_registry
from backend.tools.system import get_current_datetime


class FakeProvider(BaseLLMProvider):
    provider_name = "fake"

    def __init__(self, responses: list[LLMResponse]) -> None:
        super().__init__("fake-model")
        self._responses = list(responses)
        self.calls: list[list[LLMMessage]] = []

    async def chat(self, messages, tools=None) -> LLMResponse:
        self.calls.append(list(messages))
        return self._responses.pop(0)


@pytest.mark.asyncio
async def test_tool_registry_validates_and_rejects_unsafe_inputs():
    dt = await tool_registry.execute("get_current_datetime", {})
    assert dt["ok"] is True
    assert "time" in dt and "date" in dt

    bad_app = await tool_registry.execute("open_application", {"app_name": "powershell -c whoami"})
    assert bad_app["ok"] is False

    bad_url = await tool_registry.execute("open_website", {"target": "javascript:alert(1)"})
    assert bad_url["ok"] is False

    bad_folder = await tool_registry.execute("open_folder", {"folder_name": "../../Windows/System32"})
    assert bad_folder["ok"] is False

    unknown = await tool_registry.execute("rm_rf", {})
    assert unknown["ok"] is False


@pytest.mark.asyncio
async def test_conversation_manager_tool_loop_and_context():
    fake = FakeProvider(
        [
            LLMResponse(
                content="",
                tool_calls=[ToolCall(id="c1", name="get_current_datetime", arguments={})],
                provider="fake",
                model="fake-model",
            ),
            LLMResponse(
                content="It is currently checked.",
                tool_calls=[],
                provider="fake",
                model="fake-model",
            ),
            LLMResponse(
                content="Yes, I remember we checked the time.",
                tool_calls=[],
                provider="fake",
                model="fake-model",
            ),
        ]
    )
    mgr = ConversationManager()
    with patch("backend.services.conversation.create_llm_provider", return_value=fake):
        reply, events, prov, mod = await mgr.process_user_message("What time is it?")
        assert reply == "It is currently checked."
        assert len(events) == 1
        assert events[0]["name"] == "get_current_datetime"
        assert events[0]["result"]["ok"] is True
        assert prov == "fake"

        reply2, _, _, _ = await mgr.process_user_message("What did we just do?")
        assert "remember" in reply2
        assert len(mgr.get_public_history()) == 4

    mgr.reset()
    assert mgr.get_public_history() == []


def test_api_chat_voice_history_reset_routes():
    client = TestClient(app)

    with patch(
        "backend.api.routes.conversation_manager.process_user_message",
        new=AsyncMock(return_value=("Hello there!", [], "groq", "llama-3.3-70b-versatile")),
    ), patch(
        "backend.api.routes.tts_service.synthesize",
        new=AsyncMock(return_value=(b"RIFFfakewav", "pyttsx3")),
    ):
        res = client.post("/api/chat", json={"message": "Hi", "speak": True})
        assert res.status_code == 200
        body = res.json()
        assert body["reply"] == "Hello there!"
        assert body["audio_base64"] is not None
        assert body["state"] == "SPEAKING"

    with patch(
        "backend.api.routes.stt_service.transcribe",
        new=AsyncMock(return_value=("Open notepad", "en")),
    ), patch(
        "backend.api.routes.conversation_manager.process_user_message",
        new=AsyncMock(
            return_value=(
                "Opening Notepad.",
                [{"name": "open_application", "arguments": {"app_name": "notepad"}, "result": {"ok": True}}],
                "groq",
                "llama-3.3-70b-versatile",
            )
        ),
    ), patch(
        "backend.api.routes.tts_service.synthesize",
        new=AsyncMock(return_value=(b"RIFFfakewav", "pyttsx3")),
    ):
        res = client.post(
            "/api/voice",
            files={"audio": ("test.webm", b"0" * 512, "audio/webm")},
            data={"speak": "true"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["user_text"] == "Open notepad"
        assert body["tool_events"][0]["name"] == "open_application"

    reset_res = client.post("/api/reset")
    assert reset_res.status_code == 200
    assert get_current_datetime()["date"]


def test_stt_restricts_languages_to_english_and_hindi():
    from types import SimpleNamespace
    from backend.services.speech_to_text import SpeechToTextService

    stt = SpeechToTextService()

    # Urdu should remap to Hindi ('hi')
    ur_info = SimpleNamespace(language="ur", all_language_probs=[("ur", 0.7), ("hi", 0.2), ("en", 0.1)])
    assert stt._pick_allowed_language(ur_info) == "hi"

    # Japanese/Arabic/Spanish should pick highest probability between 'en' and 'hi'
    ja_info = SimpleNamespace(language="ja", all_language_probs=[("ja", 0.5), ("en", 0.3), ("hi", 0.05)])
    assert stt._pick_allowed_language(ja_info) == "en"

    # Mock model re-transcribing when non-allowed language is initially detected
    calls = []

    class FakeWhisperModel:
        def transcribe(self, path, language=None, **kwargs):
            calls.append(language)
            if language is None:
                return (
                    [SimpleNamespace(text="konnichiwa", no_speech_prob=0.1)],
                    SimpleNamespace(language="ja", all_language_probs=[("ja", 0.6), ("en", 0.25), ("hi", 0.05)]),
                )
            return (
                [SimpleNamespace(text="Hello", no_speech_prob=0.1)],
                SimpleNamespace(language=language, all_language_probs=None),
            )

    text, lang = stt._run_whisper(FakeWhisperModel(), "dummy.wav", None)
    assert calls == [None, "en"]
    assert text == "Hello"
    assert lang == "en"
