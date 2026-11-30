"""Central tool registry with schema validation and structured execution."""

import asyncio
from dataclasses import dataclass
import inspect
from typing import Any, Callable


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]
    requires_confirmation: bool = False


class ToolRegistry:
    """Validates and executes allowlisted assistant tools."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def list_names(self) -> list[str]:
        return list(self._tools.keys())

    def get_llm_schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            }
            for t in self._tools.values()
        ]

    def _validate(self, spec: ToolSpec, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be an object.")
        props = spec.parameters.get("properties", {})
        required = spec.parameters.get("required", [])
        cleaned: dict[str, Any] = {}
        for req in required:
            if req not in arguments or arguments[req] in (None, ""):
                raise ValueError(f"Missing required parameter '{req}'.")
        for key, val in arguments.items():
            if key not in props:
                continue
            expected_type = props[key].get("type")
            if expected_type == "string" and not isinstance(val, str):
                val = str(val)
            if isinstance(val, str):
                val = val.strip()
            cleaned[key] = val
        return cleaned

    async def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        spec = self._tools.get(name)
        if spec is None:
            return {"ok": False, "error": f"Unknown tool '{name}'."}
        try:
            cleaned = self._validate(spec, arguments)
            if inspect.iscoroutinefunction(spec.handler):
                result = await spec.handler(**cleaned)
            else:
                result = await asyncio.to_thread(spec.handler, **cleaned)
            if isinstance(result, dict):
                return {"ok": True, **result}
            return {"ok": True, "result": result}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
