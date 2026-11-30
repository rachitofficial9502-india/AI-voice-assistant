"""Google Gemini LLM provider using the official google-genai SDK."""

import json
from typing import Any
from google import genai
from google.genai import types

from backend.services.llm.base import (
    BaseLLMProvider,
    LLMError,
    LLMMessage,
    LLMResponse,
    ToolCall,
    parse_json_args,
)


class GeminiProvider(BaseLLMProvider):
    provider_name = "gemini"

    def __init__(self, model: str, api_key: str | None) -> None:
        super().__init__(model)
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set. Add it to your .env file.")
        self.client = genai.Client(api_key=api_key)

    def _build_contents(
        self, messages: list[LLMMessage]
    ) -> tuple[str | None, list[types.Content]]:
        system_parts: list[str] = []
        contents: list[types.Content] = []

        for msg in messages:
            if msg.role == "system":
                if msg.content:
                    system_parts.append(msg.content)
                continue

            if msg.role == "user":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=msg.content)],
                    )
                )
            elif msg.role == "assistant":
                parts: list[types.Part] = []
                if msg.content:
                    parts.append(types.Part.from_text(text=msg.content))
                for tc in msg.tool_calls:
                    parts.append(
                        types.Part.from_function_call(
                            name=tc.name, args=tc.arguments
                        )
                    )
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            elif msg.role == "tool":
                try:
                    resp_obj = json.loads(msg.content) if msg.content else {}
                    if not isinstance(resp_obj, dict):
                        resp_obj = {"result": resp_obj}
                except json.JSONDecodeError:
                    resp_obj = {"result": msg.content}
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=msg.name or "tool",
                                response=resp_obj,
                            )
                        ],
                    )
                )

        system_instruction = "\n\n".join(system_parts) if system_parts else None
        return system_instruction, contents

    async def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        system_instruction, contents = self._build_contents(messages)

        gemini_tools = None
        if tools:
            declarations = [
                types.FunctionDeclaration(
                    name=t["name"],
                    description=t.get("description", ""),
                    parameters_json_schema=t.get(
                        "parameters", {"type": "object", "properties": {}}
                    ),
                )
                for t in tools
            ]
            gemini_tools = [types.Tool(function_declarations=declarations)]

        cfg = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=gemini_tools,
        )

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model,
                contents=contents,
                config=cfg,
            )
        except Exception as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc

        tool_calls: list[ToolCall] = []
        for idx, fc in enumerate(getattr(response, "function_calls", None) or []):
            tool_calls.append(
                ToolCall(
                    id=getattr(fc, "id", None) or f"gemini_{idx}_{fc.name}",
                    name=fc.name,
                    arguments=parse_json_args(getattr(fc, "args", {})),
                )
            )

        text = ""
        try:
            text = (response.text or "").strip()
        except ValueError:
            text = ""

        return LLMResponse(
            content=text,
            tool_calls=tool_calls,
            provider=self.provider_name,
            model=self.model,
        )
