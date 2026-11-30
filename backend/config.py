"""Central configuration for the Personal AI Voice Assistant.

Switch AI providers by changing AI_PROVIDER below (or via .env):
    "ollama" | "openai" | "gemini" | "groq"
"""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# AI PROVIDER: "ollama" | "openai" | "gemini" | "groq"
AI_PROVIDER: str = os.getenv("AI_PROVIDER", "ollama").strip().lower()

# MODEL CONFIGURATION
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "phi")
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# API CONFIGURATION (read from environment / .env — never hardcode secrets)
OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY") or None
GEMINI_API_KEY: str | None = os.getenv("GEMINI_API_KEY") or None
GROQ_API_KEY: str | None = os.getenv("GROQ_API_KEY") or None

OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")

# SPEECH CONFIGURATION
STT_PROVIDER: str = os.getenv("STT_PROVIDER", "faster-whisper").strip().lower()
STT_MODEL: str = os.getenv("STT_MODEL", "small")
STT_DEVICE: str = os.getenv("STT_DEVICE", "auto")
STT_LANGUAGE: str = os.getenv("STT_LANGUAGE", "auto").strip().lower()  # "auto" (en/hi only), "en", or "hi"
ALLOWED_LANGUAGES: tuple[str, ...] = ("en", "hi")

TTS_PROVIDER: str = os.getenv("TTS_PROVIDER", "kokoro").strip().lower()
TTS_VOICE: str = os.getenv("TTS_VOICE", "af_heart")

# ASSISTANT CONFIGURATION
ASSISTANT_NAME: str = os.getenv("ASSISTANT_NAME", "Nova")
DEFAULT_LANGUAGE: str = os.getenv("DEFAULT_LANGUAGE", "en")
MAX_CONVERSATION_HISTORY: int = int(os.getenv("MAX_CONVERSATION_HISTORY", "20"))

SYSTEM_PROMPT: str = (
    f"You are {ASSISTANT_NAME}, a helpful, concise personal AI voice assistant running on Windows. "
    "You MUST ONLY understand and reply in English or Hindi (matching the user's language). "
    "Never reply in Japanese, Arabic, Spanish, Urdu, or any other language. "
    "Keep spoken responses clear, natural, and brief unless the user asks for detail. "
    "Use available tools when the user asks to search the internet, open websites, launch applications, "
    "open folders, or check the current date and time."
)

# APPLICATION CONFIGURATION
DEBUG: bool = os.getenv("DEBUG", "true").strip().lower() in {"1", "true", "yes"}
HOST: str = os.getenv("HOST", "127.0.0.1")
PORT: int = int(os.getenv("PORT", "8000"))
