"""Assignment tools: assign_department, assign_officer."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session_factory
from app.policy.authorize import authorize
from app.repositories.grievance import get_grievance_by_id
from app.services.assignment import create_assignment
from app.services.audit import write_audit
from app.tools.registry import register_tool


class AssignDepartmentInput(BaseModel):
    grievance_id: str
    department_id: str
    actor_id: str
    reason: str | None = None


class AssignOfficerInput(BaseModel):
    grievance_id: str
    officer_id: str
    actor_id: str
    reason: str | None = None


async def _run_assign_department(
    session: AsyncSession,
    inp: AssignDepartmentInput,
    *,
    actor_type: str,
    commit: bool,
) -> dict:
    try:
        grievance_uuid = UUID(inp.grievance_id)
        dept_uuid = UUID(inp.department_id)
        actor_uuid = UUID(inp.actor_id) if inp.actor_id else None
    except (ValueError, TypeError):
        return {
            "action": "assign_department",
            "grievance_id": inp.grievance_id,
            "success": False,
            "error": "invalid_uuid",
        }

    await authorize(
        actor_type=actor_type,
        actor_id=inp.actor_id,
        action="assign_department",
        grievance_id=inp.grievance_id,
        db=session,
    )

    grievance = await get_grievance_by_id(session, grievance_uuid)
    if grievance is None:
        return {
            "action": "assign_department",
            "grievance_id": inp.grievance_id,
            "success": False,
            "error": "grievance_not_found",
        }

    grievance.current_department_id = dept_uuid
    assignment = await create_assignment(
        session,
        grievance_id=grievance.id,
        department_id=dept_uuid,
        assigned_by_type="USER" if actor_uuid else "AI_SYSTEM",
        assigned_by_id=actor_uuid,
        reason=inp.reason or "assigned via tool",
    )
    audit = await write_audit(
        session,
        actor_type="USER" if actor_uuid else "AI_SYSTEM",
        actor_id=str(actor_uuid) if actor_uuid else None,
        action="assign_department",
        entity_type="grievance",
        entity_id=str(grievance.id),
        reason=inp.reason or "assigned via tool",
    )
    if commit:
        await session.commit()
    return {
        "action": "assign_department",
        "grievance_id": str(grievance.id),
        "department_id": str(dept_uuid),
        "assignment_id": str(assignment.id),
        "audit_id": str(audit.id) if audit else None,
        "success": True,
    }


async def assign_department_handler(
    inp: AssignDepartmentInput,
    *,
    actor_type: str = "officer",
    db: AsyncSession | None = None,
) -> dict:
    """Assign a grievance to a department after server-side authorization."""
    if db is not None:
        return await _run_assign_department(db, inp, actor_type=actor_type, commit=False)
    factory = get_session_factory()
    async with factory() as session:
        return await _run_assign_department(session, inp, actor_type=actor_type, commit=True)


async def _run_assign_officer(
    session: AsyncSession,
    inp: AssignOfficerInput,
    *,
    actor_type: str,
    commit: bool,
) -> dict:
    try:
        grievance_uuid = UUID(inp.grievance_id)
        officer_uuid = UUID(inp.officer_id)
        actor_uuid = UUID(inp.actor_id) if inp.actor_id else None
    except (ValueError, TypeError):
        return {
            "action": "assign_officer",
            "grievance_id": inp.grievance_id,
            "success": False,
            "error": "invalid_uuid",
        }

    await authorize(
        actor_type=actor_type,
        actor_id=inp.actor_id,
        action="assign_officer",
        grievance_id=inp.grievance_id,
        db=session,
    )

    grievance = await get_grievance_by_id(session, grievance_uuid)
    if grievance is None:
        return {
            "action": "assign_officer",
            "grievance_id": inp.grievance_id,
            "success": False,
            "error": "grievance_not_found",
        }
    if grievance.current_department_id is None:
        return {
            "action": "assign_officer",
            "grievance_id": inp.grievance_id,
            "success": False,
            "error": "department_required_before_officer_assignment",
        }

    grievance.current_officer_id = officer_uuid
    assignment = await create_assignment(
        session,
        grievance_id=grievance.id,
        department_id=grievance.current_department_id,
        officer_id=officer_uuid,
        assigned_by_type="USER" if actor_uuid else "AI_SYSTEM",
        assigned_by_id=actor_uuid,
        reason=inp.reason or "officer assigned via tool",
    )
    audit = await write_audit(
        session,
        actor_type="USER" if actor_uuid else "AI_SYSTEM",
        actor_id=str(actor_uuid) if actor_uuid else None,
        action="assign_officer",
        entity_type="grievance",
        entity_id=str(grievance.id),
        reason=inp.reason or "officer assigned via tool",
    )
    if commit:
        await session.commit()
    return {
        "action": "assign_officer",
        "grievance_id": str(grievance.id),
        "officer_id": str(officer_uuid),
        "assignment_id": str(assignment.id),
        "audit_id": str(audit.id) if audit else None,
        "success": True,
    }


async def assign_officer_handler(
    inp: AssignOfficerInput,
    *,
    actor_type: str = "officer",
    db: AsyncSession | None = None,
) -> dict:
    """Assign a grievance to an officer after server-side authorization."""
    if db is not None:
        return await _run_assign_officer(db, inp, actor_type=actor_type, commit=False)
    factory = get_session_factory()
    async with factory() as session:
        return await _run_assign_officer(session, inp, actor_type=actor_type, commit=True)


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
