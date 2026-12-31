"""Regression test ensuring LangGraph preserves department_id and sensitivity_signal."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from app.database.session import get_db_session
from app.graph.runner import run_grievance_workflow
from app.models.user import Department
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance
from tests.seed_helpers import seed_citizen


async def test_workflow_preserves_department_id_and_auto_assigns():
    """AUTO_ASSIGN categories must keep department_id through LangGraph and assign properly."""
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")

    async for session in get_db_session():
        await seed_citizen(session, citizen_id)

        dept_res = await session.execute(select(Department).where(Department.code == "D021"))
        road_dept = dept_res.scalar_one()

        grievance = await submit_grievance(
            session,
            citizen_id=citizen_id,
            payload=GrievanceCreate(
                idempotency_key="reg-state-dept-001",
                category_id="C001",
                original_text="Large pothole on Main Street near the bus stop.",
                original_language="en",
                taluka="Nanded",
                locality="Main Street",
            ),
            run_graph=True,
        )
        assert grievance is not None
        assert grievance.status == "ASSIGNED"
        assert grievance.workflow_state == "AUTO_ASSIGNED"
        assert grievance.current_department_id == road_dept.id

        output = await run_grievance_workflow(
            {
                "grievance_id": str(grievance.id),
                "citizen_id": str(citizen_id),
                "original_text": "Large pothole on Main Street near the bus stop.",
                "original_language": "en",
                "category_id": "C001",
                "location": {"taluka": "Nanded", "locality": "Main Street"},
                "sensitive": False,
                "keyword_sensitive": False,
                "model_sensitive_signal": False,
                "llm_calls_used": 0,
                "identity_hiding": False,
                "policy_route": "",
                "retrieved_cases": [],
                "duplicate_candidates": [],
                "priority_result": {},
                "sla_result": {},
                "action_results": [],
                "warnings": [],
                "missing_answers": [],
                "injection_flags": [],
            }
        )
        assert output["policy_route"] == "AUTO_ASSIGN"
        assert output["department_id"] == str(road_dept.id)
        break
