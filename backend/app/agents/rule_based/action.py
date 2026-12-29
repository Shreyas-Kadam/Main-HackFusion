"""Action execution agent — Phase 2.

Rule-based agent with 0 model calls. Maps the policy gate result to an
allow-listed set of actions and executes each through the tool registry.

Every tool re-checks: identity, role, department scope, current status,
policy result, sensitivity, required approval, idempotency.

Allow-listed actions (Blueprint 12.1):
  acknowledge_grievance, assign_department, assign_officer,
  create_work_order, send_in_app_notification, send_mock_department_webhook,
  create_human_review, escalate_grievance, update_grievance_status,
  request_citizen_information, propose_resolution

All state changes are transactional and audited.
Never auto-close a sensitive grievance.

Owned by Shubham.
"""

from typing import Any, Dict, List, Optional

from app.tools.registry import registry, ToolDefinition
from app.policy.authorize import Actor, authorize, AuthorizationError


# Actions that may never be auto-executed on a sensitive grievance
SENSITIVE_BLOCKED_ACTIONS = {
    "update_grievance_status",
    "propose_resolution",
    "escalate_grievance",
}

# Actions that require human approval before execution
HUMAN_APPROVAL_REQUIRED = {
    "create_work_order",
    "propose_resolution",
    "update_grievance_status",
}


class ActionAgent:
    """Executes policy-permitted actions through the allow-listed registry."""

    def __init__(self, actor: Actor) -> None:
        self.actor = actor

    async def execute(
        self,
        allowed_actions: List[str],
        sensitive: bool,
        policy_route: str,
        grievance_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Execute the allowed actions for a grievance.

        Returns a list of action results (one per attempted action).
        Sensitive cases: blocks auto-closure actions, requires human review.
        """
        context = context or {}
        results: List[Dict[str, Any]] = []

        for action in allowed_actions:
            result = await self._execute_one(
                action,
                sensitive=sensitive,
                policy_route=policy_route,
                grievance_id=grievance_id,
                idempotency_key=idempotency_key,
                context=context,
            )
            results.append(result)

        return results

    async def _execute_one(
        self,
        action: str,
        sensitive: bool,
        policy_route: str,
        grievance_id: Optional[str],
        idempotency_key: Optional[str],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Execute a single action with all guards."""

        # Guard 1: authorization
        try:
            authorize(self.actor, action, grievance_id)
        except AuthorizationError as exc:
            return {
                "action": action,
                "success": False,
                "error": f"Authorization refused: {exc}",
                "audited": True,
            }

        # Guard 2: sensitive cases cannot be auto-closed or auto-resolved
        if sensitive and action in SENSITIVE_BLOCKED_ACTIONS:
            if policy_route != "SENSITIVE_REVIEW":
                return {
                    "action": action,
                    "success": False,
                    "error": (
                        f"Action '{action}' blocked on sensitive grievance. "
                        f"Requires human review."
                    ),
                    "audited": True,
                }

        # Guard 3: human-approval-required actions need explicit sign-off
        if action in HUMAN_APPROVAL_REQUIRED and not context.get("human_approved"):
            return {
                "action": action,
                "success": False,
                "error": f"Action '{action}' requires human approval.",
                "audited": True,
            }

        # Guard 4: execute via registry
        tool = registry.get(action)
        if tool is None:
            return {
                "action": action,
                "success": False,
                "error": f"Tool not registered: {action}",
                "audited": True,
            }

        try:
            tool_result = await registry.execute(action, self.actor, {
                "grievance_id": grievance_id,
                "idempotency_key": idempotency_key,
                **context,
            })
            return {
                "action": action,
                "success": tool_result.get("success", False),
                "data": tool_result.get("data"),
                "error": tool_result.get("error"),
                "audited": True,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "action": action,
                "success": False,
                "error": str(exc),
                "audited": True,
            }


# Register the action agent as a discoverable entry point
async def run_action_agent(
    actor: Actor,
    allowed_actions: List[str],
    sensitive: bool,
    policy_route: str,
    grievance_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Convenience entry point for the graph action node."""
    agent = ActionAgent(actor)
    return await agent.execute(
        allowed_actions=allowed_actions,
        sensitive=sensitive,
        policy_route=policy_route,
        grievance_id=grievance_id,
        idempotency_key=idempotency_key,
        context=context,
    )
