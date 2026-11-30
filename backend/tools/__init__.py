"""Default populated ToolRegistry for the assistant."""

from backend.tools.applications import APPLICATION_TOOLS
from backend.tools.browser import BROWSER_TOOLS
from backend.tools.registry import ToolRegistry
from backend.tools.system import SYSTEM_TOOLS


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for spec in [*BROWSER_TOOLS, *APPLICATION_TOOLS, *SYSTEM_TOOLS]:
        registry.register(spec)
    return registry


tool_registry = build_default_registry()
