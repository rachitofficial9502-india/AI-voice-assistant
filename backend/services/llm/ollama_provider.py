"""Local Ollama LLM provider using Ollama's HTTP /api/chat endpoint."""

import logging
from typing import Any
import httpx

from backend.services.llm.base import (
    BaseLLMProvider,
    LLMError,
    LLMMessage,
    LLMResponse,
    ToolCall,
    parse_json_args,
    to_openai_tools,
)

logger = logging.getLogger(__name__)


class OllamaProvider(BaseLLMProvider):
    provider_name = "ollama"

    def __init__(self, model: str, base_url: str = "http://localhost:11434") -> None:
        super().__init__(model)
        self.base_url = base_url.rstrip("/")

    def _serialize_messages(self, messages: list[LLMMessage]) -> list[dict[str, Any]]:
        serialized: list[dict[str, Any]] = []
        for msg in messages:
            entry: dict[str, Any] = {"role": msg.role, "content": msg.content or ""}
            if msg.role == "assistant" and msg.tool_calls:
                entry["tool_calls"] = [
                    {"function": {"name": tc.name, "arguments": tc.arguments}}
                    for tc in msg.tool_calls
                ]
            serialized.append(entry)
        return serialized

    async def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._serialize_messages(messages),
            "stream": False,
        }
        formatted_tools = to_openai_tools(tools)
        if formatted_tools:
            payload["tools"] = formatted_tools

        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                # Some lightweight local models (e.g. phi) reject the `tools` parameter.
                if resp.status_code == 400 and "tools" in payload and "tool" in resp.text.lower():
                    logger.warning(
                        "Ollama model '%s' does not support native tools; retrying without tools.",
                        self.model,
                    )
                    payload.pop("tools", None)
                    resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.ConnectError as exc:
            raise LLMError(
                f"Could not connect to Ollama at {self.base_url}. Ensure Ollama is running."
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc

        msg = data.get("message") or {}
        raw_calls = msg.get("tool_calls") or []
        tool_calls = [
            ToolCall(
                id=f"ollama_{idx}_{tc.get('function', {}).get('name', 'tool')}",
                name=tc.get("function", {}).get("name", ""),
                arguments=parse_json_args(tc.get("function", {}).get("arguments")),
            )
            for idx, tc in enumerate(raw_calls)
            if tc.get("function", {}).get("name")
        ]
        return LLMResponse(
            content=(msg.get("content") or "").strip(),
            tool_calls=tool_calls,
            provider=self.provider_name,
            model=self.model,
        )
