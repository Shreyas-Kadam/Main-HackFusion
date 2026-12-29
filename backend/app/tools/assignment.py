"""Assignment tools — Phase 1 stub.

- assign_department: assigns a grievance to a department (policy gate + role check)
- assign_officer: assigns to an officer within department scope

Real implementation (H16): calls Akash's assignment service, writes audit,
transactional status change.

Owned by Shubham (tool definitions); Akash owns the underlying service.
"""

from typing import Any, Dict, Optional
from app.tools.registry import registry, ToolDefinition


async def assign_department(
    actor: Any,
    grievance_id: str,
    department_id: str,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Assign a grievance to a department.

    Guard: policy gate + role check. Actor must be officer or admin.
    """
    from app.policy.authorize import authorize, AuthorizationError

    try:
        authorize(actor, "assign_department", grievance_id)
    except AuthorizationError as exc:
        return {"success": False, "error": str(exc), "audited": True}

    return {
        "success": True,
        "data": {
            "grievance_id": grievance_id,
            "department_id": department_id,
            "assigned_by": getattr(actor, "user_id", "unknown"),
            "idempotency_key": idempotency_key,
        },
        "audited": True,
    }


async def assign_officer(
    actor: Any,
    grievance_id: str,
    officer_id: str,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Assign a grievance to a specific officer.

    Guard: department scope — officer must be in the same department.
    """
    from app.policy.authorize import authorize, AuthorizationError

    try:
        authorize(actor, "assign_officer", grievance_id)
    except AuthorizationError as exc:
        return {"success": False, "error": str(exc), "audited": True}

    return {
        "success": True,
        "data": {
            "grievance_id": grievance_id,
            "officer_id": officer_id,
            "assigned_by": getattr(actor, "user_id", "unknown"),
            "idempotency_key": idempotency_key,
        },
        "audited": True,
    }


registry.register(
    ToolDefinition(
        name="assign_department",
        purpose="Assign a grievance to a department",
        fn=assign_department,
        guard="Policy gate + role check",
    )
)
registry.register(
    ToolDefinition(
        name="assign_officer",
        purpose="Assign a grievance to an officer",
        fn=assign_officer,
        guard="Department scope",
    )
)
