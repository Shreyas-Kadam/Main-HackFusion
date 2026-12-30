"""Action tool registry: register only approved tools, each with a Pydantic input schema."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ToolSpec(BaseModel):
    name: str
    input_schema: type[BaseModel]
    handler: Any
    guard: str = "authenticated"


_TOOLS: dict[str, ToolSpec] = {}


def register_tool(
    *,
    name: str,
    input_schema: type[BaseModel],
    handler: Any,
    guard: str = "authenticated",
) -> None:
    """Register an action tool.  Only approved tools may be executed."""
    _TOOLS[name] = ToolSpec(
        name=name,
        input_schema=input_schema,
        handler=handler,
        guard=guard,
    )


def get_tool(name: str) -> ToolSpec | None:
    """Return a registered tool spec, or None if not registered."""
    return _TOOLS.get(name)


def list_tools() -> list[str]:
    """Return all registered tool names."""
    return list(_TOOLS.keys())
