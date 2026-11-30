"""Factory for instantiating the configured LLM provider."""

from backend import config
from backend.services.llm.base import BaseLLMProvider, LLMError
from backend.services.llm.gemini_provider import GeminiProvider
from backend.services.llm.groq_provider import GroqProvider
from backend.services.llm.ollama_provider import OllamaProvider
from backend.services.llm.openai_provider import OpenAIProvider


def create_llm_provider(provider_name: str | None = None) -> BaseLLMProvider:
    """Create an LLM provider instance from central configuration."""
    selected = (provider_name or config.AI_PROVIDER).strip().lower()

    if selected == "ollama":
        return OllamaProvider(model=config.OLLAMA_MODEL, base_url=config.OLLAMA_BASE_URL)
    if selected == "openai":
        return OpenAIProvider(model=config.OPENAI_MODEL, api_key=config.OPENAI_API_KEY)
    if selected == "gemini":
        return GeminiProvider(model=config.GEMINI_MODEL, api_key=config.GEMINI_API_KEY)
    if selected == "groq":
        return GroqProvider(model=config.GROQ_MODEL, api_key=config.GROQ_API_KEY)

    raise LLMError(
        f"Unsupported AI_PROVIDER '{selected}'. Choose one of: ollama, openai, gemini, groq."
    )
