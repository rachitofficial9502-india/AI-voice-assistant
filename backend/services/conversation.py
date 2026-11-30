"""Provider-independent conversation manager."""

import json
from typing import Any

from backend import config
from backend.services.llm.base import LLMMessage
from backend.services.llm.factory import create_llm_provider
from backend.tools import tool_registry


class ConversationManager:
    """Maintains conversation history and orchestrates LLM + tool calls."""

    def __init__(self) -> None:
        self._history: list[LLMMessage] = []

    def reset(self) -> None:
        self._history.clear()

    def _trim_history(self) -> None:
        limit = max(2, config.MAX_CONVERSATION_HISTORY)
        if len(self._history) > limit:
            self._history = self._history[-limit:]
        # Avoid starting trimmed history with an orphaned tool message.
        while self._history and self._history[0].role == "tool":
            self._history.pop(0)

    def _build_messages(self) -> list[LLMMessage]:
        return [LLMMessage(role="system", content=config.SYSTEM_PROMPT), *self._history]

    def get_public_history(self) -> list[dict[str, Any]]:
        return [
            {"role": msg.role, "content": msg.content}
            for msg in self._history
            if msg.role in {"user", "assistant"} and msg.content
        ]

    async def process_user_message(
        self, user_text: str
    ) -> tuple[str, list[dict[str, Any]], str, str]:
        """Send user message through the configured LLM provider and handle any tool calls."""
        provider = create_llm_provider()
        self._history.append(LLMMessage(role="user", content=user_text.strip()))
        self._trim_history()

        tool_events: list[dict[str, Any]] = []
        tools = tool_registry.get_llm_schemas()

        reply = ""
        for _ in range(3):
            response = await provider.chat(self._build_messages(), tools=tools)
            if not response.tool_calls:
                reply = response.content or "Done."
                self._history.append(LLMMessage(role="assistant", content=reply))
                self._trim_history()
                return reply, tool_events, response.provider, response.model

            self._history.append(
                LLMMessage(
                    role="assistant",
                    content=response.content,
                    tool_calls=response.tool_calls,
                )
            )
            for tc in response.tool_calls:
                result = await tool_registry.execute(tc.name, tc.arguments)
                tool_events.append(
                    {"name": tc.name, "arguments": tc.arguments, "result": result}
                )
                self._history.append(
                    LLMMessage(
                        role="tool",
                        name=tc.name,
                        tool_call_id=tc.id,
                        content=json.dumps(result),
                    )
                )

        # Finalize if tool loop hit max rounds
        final_resp = await provider.chat(self._build_messages(), tools=None)
        reply = final_resp.content or "Done."
        self._history.append(LLMMessage(role="assistant", content=reply))
        self._trim_history()
        return reply, tool_events, final_resp.provider, final_resp.model


conversation_manager = ConversationManager()
