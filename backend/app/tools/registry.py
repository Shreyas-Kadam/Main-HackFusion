"""Action tool registry: register only approved tools, each with a Pydantic input schema."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.policy.authorize import authorize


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


async def execute_tool(
    name: str,
    payload: dict[str, Any],
    *,
    actor_type: str,
    actor_id: str,
    grievance_id: str | None = None,
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """Validate tool registration, enforce server-side authorization, and execute."""
    spec = get_tool(name)
    if spec is None:
        raise PermissionError(f"tool_not_registered: {name}")

    target_grievance = grievance_id or payload.get("grievance_id")
    await authorize(
        actor_type=actor_type,
        actor_id=actor_id,
        action=name,
        grievance_id=str(target_grievance) if target_grievance else None,
        db=db,
    )

    validated = spec.input_schema(**payload)
    return await spec.handler(
        validated,
        actor_type=actor_type,
        db=db,
    )
