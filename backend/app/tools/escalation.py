"""Escalation tools: escalate_grievance."""

from __future__ import annotations

from app.tools.registry import register_tool, ToolSpec
from pydantic import BaseModel


class EscalateInput(BaseModel):
    grievance_id: str
    trigger_key: str
    actor_id: str | None = None


async def escalate_handler(inp: EscalateInput) -> dict:
    return {
        "action": "escalate_grievance",
        "grievance_id": inp.grievance_id,
        "trigger_key": inp.trigger_key,
        "success": True,
        "message": "stub - implement with escalation service",
    }


register_tool(
    name="escalate_grievance",
    input_schema=EscalateInput,
    handler=escalate_handler,
    guard="officer_scope",
)
