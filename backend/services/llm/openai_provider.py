"""OpenAI LLM provider."""

from typing import Any
from openai import AsyncOpenAI, OpenAIError

from backend.services.llm.base import (
    BaseLLMProvider,
    LLMError,
    LLMMessage,
    LLMResponse,
    parse_openai_response,
    to_openai_messages,
    to_openai_tools,
)


class OpenAIProvider(BaseLLMProvider):
    provider_name = "openai"

    def __init__(self, model: str, api_key: str | None) -> None:
        super().__init__(model)
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not set. Add it to your .env file.")
        self.client = AsyncOpenAI(api_key=api_key)

    async def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(messages),
        }
        formatted_tools = to_openai_tools(tools)
        if formatted_tools:
            kwargs["tools"] = formatted_tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await self.client.chat.completions.create(**kwargs)
        except OpenAIError as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc

        return parse_openai_response(
            response.choices[0].message, self.provider_name, self.model
        )
