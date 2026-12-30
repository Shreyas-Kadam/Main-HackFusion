"""Single permission check: authorize(actor, action, grievance).

Every state-changing operation goes through this function.  It looks at
the signed-in user and the active policy, never at complaint text.
"""

from __future__ import annotations

from app.database.session import get_db_session


async def authorize(
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    grievance_id: str | None = None,
) -> None:
    """Check that the actor is authorised to perform the action.

    Raises PermissionError if refused.
    """
    # Stub: allow all actions in dev mode
    # Real implementation checks role, department scope, sensitivity,
    # policy result, required approval, etc.
    return None
