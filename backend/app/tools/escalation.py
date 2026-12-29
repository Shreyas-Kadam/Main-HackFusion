"""Escalation tool — Phase 1 stub.

escalate_grievance: raises an SLA escalation (threshold + idempotency).
Real implementation (H16/H24 Extension 7): uses advance_level(), creates
sla_escalations record, triggers once per trigger key.

Owned by Shubham.
"""

from typing import Any, Dict, Optional
from app.tools.registry import registry, ToolDefinition
from app.policy.activation import advance_level


async def escalate_grievance(
    actor: Any,
    grievance_id: str,
    trigger_key: str,
    current_level: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Escalate a grievance one level up the ladder.

    Guard: threshold + idempotency. Each trigger key counted once.
    """
    from app.policy.authorize import authorize, AuthorizationError

    try:
        authorize(actor, "escalate_grievance", grievance_id)
    except AuthorizationError as exc:
        return {"success": False, "error": str(exc), "audited": True}

    step = advance_level(grievance_id, trigger_key, current_level)

    return {
        "success": True,
        "data": {
            "grievance_id": grievance_id,
            "trigger_key": trigger_key,
            "from_level": step.from_level,
            "to_level": step.to_level,
            "escalation_hours": step.escalation_hours,
            "triggered_at": step.triggered_at,
            "idempotency_key": idempotency_key,
        },
        "audited": True,
    }


registry.register(
    ToolDefinition(
        name="escalate_grievance",
        purpose="Raise SLA escalation",
        fn=escalate_grievance,
        guard="Threshold + idempotency",
    )
)
