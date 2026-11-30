"""Provider-independent LLM interface and normalized message/tool types."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import json
from typing import Any


class LLMError(Exception):
    """Raised when an LLM provider fails or is misconfigured."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMMessage:
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class LLMResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    provider: str = ""
    model: str = ""


class BaseLLMProvider(ABC):
    """Common interface implemented by every LLM provider."""

    provider_name: str = "base"

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    async def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        """Send conversation messages and return a normalized response."""


def parse_json_args(raw_args: Any) -> dict[str, Any]:
    """Parse tool arguments from either a dict or a JSON string."""
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str) and raw_args.strip():
        try:
            parsed = json.loads(raw_args)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"raw": raw_args}
    return {}


def to_openai_messages(messages: list[LLMMessage]) -> list[dict[str, Any]]:
    """Convert normalized LLMMessages into OpenAI-compatible chat dicts."""
    result: list[dict[str, Any]] = []
    for msg in messages:
        if msg.role == "tool":
            result.append(
                {
                    "role": "tool",
                    "tool_call_id": msg.tool_call_id or "",
                    "content": msg.content,
                }
            )
            continue

        entry: dict[str, Any] = {"role": msg.role, "content": msg.content or ""}
        if msg.role == "assistant" and msg.tool_calls:
            entry["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments),
                    },
                }
                for tc in msg.tool_calls
            ]
        result.append(entry)
    return result


def to_openai_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Convert neutral tool schemas into OpenAI-compatible function tool dicts."""
    if not tools:
        return None
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}}),
            },
        }
        for t in tools
    ]


def parse_openai_response(
    choice_message: Any,
    provider_name: str,
    model: str,
) -> LLMResponse:
    """Normalize an OpenAI/Groq chat completion message object."""
    tool_calls: list[ToolCall] = []
    for tc in getattr(choice_message, "tool_calls", None) or []:
        fn = getattr(tc, "function", None)
        if fn is None:
            continue
        tool_calls.append(
            ToolCall(
                id=getattr(tc, "id", "") or f"call_{fn.name}",
                name=fn.name,
                arguments=parse_json_args(getattr(fn, "arguments", {})),
            )
        )
    return LLMResponse(
        content=(getattr(choice_message, "content", None) or "").strip(),
        tool_calls=tool_calls,
        provider=provider_name,
        model=model,
    )
