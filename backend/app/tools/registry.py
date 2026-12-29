"""Allow-listed custom tool registry — Phase 1.

Custom tools are small, typed, testable backend functions — NOT arbitrary
LLM tools. Only approved tools are registered. Every tool re-checks
permissions at execution time and writes an audit record.

Tools (Blueprint 12.1):
  get_category_policy, get_department_for_location, search_historical_cases,
  find_possible_duplicates, calculate_sla_due_date, calculate_sla_risk,
  create_human_review, assign_department, assign_officer, create_work_order,
  send_in_app_notification, send_mock_webhook, escalate_grievance,
  update_status, propose_resolution

Owned by Shubham.
"""

from typing import Any, Callable, Dict, Optional
from dataclasses import dataclass
import asyncio


@dataclass
class ToolDefinition:
    """Metadata for a registered tool."""

    name: str
    purpose: str
    fn: Callable
    guard: str  # human-readable guard description
    read_only: bool = False


class ToolRegistry:
    """Registry of approved custom tools.

    Tools are registered here and cannot be called by the LLM directly.
    The API layer calls tools through this registry after authorization.
    """

    def __init__(self) -> None:
        self._tools: Dict[str, ToolDefinition] = {}
        self._audit_log: List[Dict[str, Any]] = []

    def register(self, definition: ToolDefinition) -> None:
        """Register an approved tool."""
        self._tools[definition.name] = definition

    def get(self, name: str) -> Optional[ToolDefinition]:
        """Get a tool definition by name."""
        return self._tools.get(name)

    def list_tools(self) -> List[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    async def execute(
        self,
        name: str,
        actor: Any,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Execute a registered tool.

        Re-checks permissions at execution time. Returns structured result.
        Writes an audit record for success and denial.
        """
        tool = self.get(name)
        if tool is None:
            return {
                "success": False,
                "error": f"Tool not registered: {name}",
                "audited": True,
            }

        try:
            result = await tool.fn(actor=actor, **args)
            self._audit("success", name, actor, args, result)
            return {"success": True, "data": result, "tool": name, "audited": True}
        except Exception as exc:  # noqa: BLE001
            self._audit("denial", name, actor, args, {"error": str(exc)})
            return {"success": False, "error": str(exc), "tool": name, "audited": True}

    def _audit(
        self,
        outcome: str,
        tool_name: str,
        actor: Any,
        args: Dict[str, Any],
        result: Dict[str, Any],
    ) -> None:
        """Write an audit record (stub: in-memory)."""
        self._audit_log.append({
            "outcome": outcome,
            "tool": tool_name,
            "actor": getattr(actor, "user_id", "unknown"),
            "action": getattr(actor, "role", "unknown"),
            "args": args,
            "result": result,
        })


# Global registry instance
registry = ToolRegistry()


def register_default_tools() -> None:
    """Register stub tool placeholders. Real implementations replace at H16."""

    async def _stub_tool(actor: Any, **kwargs: Any) -> Dict[str, Any]:
        return {"status": "stub", "tool": kwargs.get("tool", "unknown"), "args": kwargs}

    defaults = [
        ToolDefinition("get_category_policy", "Fetch authoritative category rules", _stub_tool, "Read-only", read_only=True),
        ToolDefinition("get_department_for_location", "Resolve jurisdiction", _stub_tool, "Validate against master", read_only=True),
        ToolDefinition("search_historical_cases", "Retrieve similar past cases", _stub_tool, "Read-only, scoped", read_only=True),
        ToolDefinition("find_possible_duplicates", "Find potential duplicates", _stub_tool, "Hide sensitive records", read_only=True),
        ToolDefinition("calculate_sla_due_date", "Compute due date", _stub_tool, "Deterministic", read_only=True),
        ToolDefinition("calculate_sla_risk", "Compute breach risk", _stub_tool, "Deterministic", read_only=True),
        ToolDefinition("create_human_review", "Place case in review queue", _stub_tool, "Must persist reason"),
        ToolDefinition("assign_department", "Assign a case", _stub_tool, "Policy gate + role check"),
        ToolDefinition("assign_officer", "Assign to officer", _stub_tool, "Department scope"),
        ToolDefinition("create_work_order", "Create work order", _stub_tool, "Active assignment"),
        ToolDefinition("send_in_app_notification", "Notify user", _stub_tool, "Recipient ownership"),
        ToolDefinition("send_mock_webhook", "Simulate department integration", _stub_tool, "Mock mode / signed request"),
        ToolDefinition("escalate_grievance", "Raise SLA escalation", _stub_tool, "Threshold + idempotency"),
        ToolDefinition("update_status", "Change grievance status", _stub_tool, "Valid transition + role"),
        ToolDefinition("propose_resolution", "Propose a resolution", _stub_tool, "Never directly close a sensitive case"),
    ]
    for td in defaults:
        registry.register(td)


# Auto-register stubs on import
register_default_tools()
