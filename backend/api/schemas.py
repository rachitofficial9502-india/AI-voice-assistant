"""Pydantic request and response schemas for the API."""

from typing import Any
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    provider: str
    model: str
    stt_provider: str
    tts_provider: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    speak: bool = True


class ToolEvent(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class ChatResponse(BaseModel):
    user_text: str
    reply: str
    provider: str
    model: str
    audio_base64: str | None = None
    audio_mime: str | None = None
    tool_events: list[ToolEvent] = Field(default_factory=list)
    state: str = "IDLE"


class ResetResponse(BaseModel):
    status: str
    message: str


class HistoryResponse(BaseModel):
    messages: list[dict[str, Any]]
    provider: str
    model: str
