"""Escalation tools: escalate_grievance."""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.policy.authorize import authorize
from app.tools.registry import register_tool


class EscalateInput(BaseModel):
    grievance_id: str
    trigger_key: str
    actor_id: str | None = None


async def escalate_handler(
    inp: EscalateInput,
    *,
    actor_type: str = "officer",
    db: AsyncSession | None = None,
) -> dict:
    await authorize(
        actor_type=actor_type,
        actor_id=inp.actor_id or "",
        action="escalate_grievance",
        grievance_id=inp.grievance_id,
        db=db,
    )
    return {
        "action": "escalate_grievance",
        "grievance_id": inp.grievance_id,
        "trigger_key": inp.trigger_key,
        "success": True,
    }


register_tool(
    name="escalate_grievance",
    input_schema=EscalateInput,
    handler=escalate_handler,
    guard="officer_scope",
)
