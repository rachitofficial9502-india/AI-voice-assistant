"""FastAPI routes for text chat, voice interaction, history, and reset."""

import base64
import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from backend import config
from backend.api.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    HistoryResponse,
    ResetResponse,
    ToolEvent,
)
from backend.services.conversation import conversation_manager
from backend.services.llm.base import LLMError
from backend.services.speech_to_text import STTError, stt_service
from backend.services.text_to_speech import TTSError, tts_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["assistant"])


def _active_model() -> str:
    models = {
        "ollama": config.OLLAMA_MODEL,
        "openai": config.OPENAI_MODEL,
        "gemini": config.GEMINI_MODEL,
        "groq": config.GROQ_MODEL,
    }
    return models.get(config.AI_PROVIDER, "unknown")


async def _synthesize_optional(text: str, speak: bool) -> tuple[str | None, str | None]:
    if not speak or not text.strip():
        return None, None
    try:
        wav_bytes, _engine = await tts_service.synthesize(text)
        return base64.b64encode(wav_bytes).decode("ascii"), "audio/wav"
    except TTSError as exc:
        logger.warning("TTS synthesis failed: %s", exc)
        return None, None


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health and active configuration summary (no secrets)."""
    return HealthResponse(
        status="ok",
        provider=config.AI_PROVIDER,
        model=_active_model(),
        stt_provider=config.STT_PROVIDER,
        tts_provider=config.TTS_PROVIDER,
    )


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(payload: ChatRequest) -> ChatResponse:
    """Process a text message through the active LLM and optionally return speech audio."""
    try:
        reply, tool_events, provider, model = await conversation_manager.process_user_message(
            payload.message
        )
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    audio_b64, audio_mime = await _synthesize_optional(reply, payload.speak)
    return ChatResponse(
        user_text=payload.message,
        reply=reply,
        provider=provider,
        model=model,
        audio_base64=audio_b64,
        audio_mime=audio_mime,
        tool_events=[ToolEvent(**ev) for ev in tool_events],
        state="SPEAKING" if audio_b64 else "IDLE",
    )


@router.post("/voice", response_model=ChatResponse)
async def voice_endpoint(
    audio: UploadFile = File(...),
    speak: bool = Form(True),
) -> ChatResponse:
    """Transcribe uploaded speech locally, generate a reply, and return TTS audio."""
    audio_bytes = await audio.read()
    try:
        user_text, _lang = await stt_service.transcribe(
            audio_bytes, filename=audio.filename or "recording.webm"
        )
    except STTError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        reply, tool_events, provider, model = await conversation_manager.process_user_message(
            user_text
        )
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    audio_b64, audio_mime = await _synthesize_optional(reply, speak)
    return ChatResponse(
        user_text=user_text,
        reply=reply,
        provider=provider,
        model=model,
        audio_base64=audio_b64,
        audio_mime=audio_mime,
        tool_events=[ToolEvent(**ev) for ev in tool_events],
        state="SPEAKING" if audio_b64 else "IDLE",
    )


@router.post("/reset", response_model=ResetResponse)
async def reset_endpoint() -> ResetResponse:
    """Clear conversation history."""
    conversation_manager.reset()
    return ResetResponse(status="ok", message="Conversation reset.")


@router.get("/history", response_model=HistoryResponse)
async def history_endpoint() -> HistoryResponse:
    """Return current in-memory conversation history."""
    return HistoryResponse(
        messages=conversation_manager.get_public_history(),
        provider=config.AI_PROVIDER,
        model=_active_model(),
    )
