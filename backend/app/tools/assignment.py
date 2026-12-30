"""Assignment tools: assign_department, assign_officer."""

from __future__ import annotations

from app.tools.registry import register_tool, ToolSpec
from pydantic import BaseModel


class AssignDepartmentInput(BaseModel):
    grievance_id: str
    department_id: str
    actor_id: str


class AssignOfficerInput(BaseModel):
    grievance_id: str
    officer_id: str
    actor_id: str


async def assign_department_handler(inp: AssignDepartmentInput) -> dict:
    return {
        "action": "assign_department",
        "grievance_id": inp.grievance_id,
        "department_id": inp.department_id,
        "success": True,
        "message": "stub - implement with service layer",
    }


async def assign_officer_handler(inp: AssignOfficerInput) -> dict:
    return {
        "action": "assign_officer",
        "grievance_id": inp.grievance_id,
        "officer_id": inp.officer_id,
        "success": True,
        "message": "stub - implement with service layer",
    }


register_tool(
    name="assign_department",
    input_schema=AssignDepartmentInput,
    handler=assign_department_handler,
    guard="officer_scope",
)
register_tool(
    name="assign_officer",
    input_schema=AssignOfficerInput,
    handler=assign_officer_handler,
    guard="officer_scope",
)
