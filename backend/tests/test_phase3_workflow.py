"""Phase 3 tests: LangGraph workflow routing, persistence, and real action tools."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

from app.agents.rule_based.action import execute_action
from app.graph.runner import run_grievance_workflow
from app.graph.workflow import _route_after_policy_gate
from app.models.audit import AuditLog
from app.models.grievance import Assignment, Grievance
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance
from app.tools.assignment import (
    AssignDepartmentInput,
    AssignOfficerInput,
    assign_department_handler,
    assign_officer_handler,
)


def _base_state(text_val: str, category_id: str | None = "C001") -> dict:
    return {
        "grievance_id": str(uuid4()),
        "citizen_id": str(uuid4()),
        "original_text": text_val,
        "original_language": "en",
        "normalized_text_en": "",
        "category_id": category_id,
        "location": {"taluka": "Nanded", "locality": "Main Road"},
        "sensitive": False,
        "keyword_sensitive": False,
        "model_sensitive_signal": False,
        "llm_calls_used": 0,
        "identity_hiding": False,
        "policy_route": "",
        "embedding_ref": None,
        "retrieved_cases": [],
        "duplicate_candidates": [],
        "priority_result": {},
        "sla_result": {},
        "human_review_id": None,
        "action_results": [],
        "warnings": [],
        "trace_id": None,
        "policy_version": "V1",
        "missing_answers": [],
        "injection_flags": [],
        "sentiment": None,
        "ai_summary": None,
    }


def _seed_citizen_and_officer(factory) -> tuple[UUID, UUID, UUID]:
    """Seed citizen, officer, and return (citizen_id, officer_id, dept_id) — Postgres-safe."""

    async def _run():
        now = datetime.now(UTC)
        async with factory() as session:
            dept = (await session.execute(select(Department))).scalars().first()
            citizen_id = uuid4()
            officer_id = uuid4()

            for uid, email in (
                (citizen_id, "p3-citizen@demo.in"),
                (officer_id, "p3-officer@demo.in"),
            ):
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) "
                        "VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": uid, "email": email},
                )

            session.add_all([
                Profile(id=citizen_id, email="p3-citizen@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=citizen_id,
                    profile_id=citizen_id,
                    phone_e164="+919888888801",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
                Profile(id=officer_id, email="p3-officer@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=officer_id,
                    profile_id=officer_id,
                    department_id=dept.id,
                    can_review_sensitive=False,
                    officer_level="duty",
                ),
            ])
            await session.commit()
            return citizen_id, officer_id, dept.id

    return asyncio.run(_run())


def test_conditional_routing_helper():
    """Route helper sends review routes to human_review and others to action."""
    assert _route_after_policy_gate({"policy_route": "SENSITIVE_REVIEW"}) == "human_review"
    assert _route_after_policy_gate({"policy_route": "HUMAN_REVIEW"}) == "human_review"
    assert _route_after_policy_gate({}) == "human_review"
    assert _route_after_policy_gate({"policy_route": "AUTO_ASSIGN"}) == "action"
    assert _route_after_policy_gate({"policy_route": "AUTO_ASSIGN_AND_FLAG"}) == "action"


@pytest.mark.asyncio
async def test_workflow_skips_duplicate_embedding_for_sensitive_case(monkeypatch):
    """Sensitive grievance skips intake LLM, retrieval, AND duplicate detection."""
    calls = {"intake": 0, "retrieval": 0, "duplicate": 0}

    async def _fake_intake(**_kwargs):
        calls["intake"] += 1
        return {"category_id": "C001", "normalized_text_en": "x", "sensitivity_signal": False}

    async def _fake_retrieval(**_kwargs):
        calls["retrieval"] += 1
        return {"retrieved_cases": [], "warnings": []}

    async def _fake_duplicate(**_kwargs):
        calls["duplicate"] += 1
        return {"candidates": [], "decision": "NONE", "reason": "none"}

    import app.graph.nodes as nodes_mod

    monkeypatch.setattr(nodes_mod, "intake_extraction", _fake_intake)
    monkeypatch.setattr(nodes_mod, "retrieve_historical_cases", _fake_retrieval)
    monkeypatch.setattr(nodes_mod, "find_duplicates", _fake_duplicate)

    out = await run_grievance_workflow(_base_state("Domestic violence report", category_id="C001"))

    assert calls == {"intake": 0, "retrieval": 0, "duplicate": 0}
    assert out["policy_route"] == "SENSITIVE_REVIEW"
    assert out["sensitive"] is True
    assert out["human_review_required"] is True
    assert out["action_results"] == []


@pytest.mark.asyncio
async def test_workflow_computes_sla_due_at_from_category_sla_days():
    """sla_priority_node must receive sla_days from policy_node and compute sla_due_at."""
    out = await run_grievance_workflow(
        _base_state("Broken water pipe leaking on Main Road", category_id="C002")
    )
    assert out["priority_result"].get("priority") is not None
    assert out["priority_result"].get("priority_score") is not None
    assert out["sla_result"].get("sla_days") is not None
    assert out["sla_result"].get("sla_due_at") is not None


def test_submit_grievance_persists_priority_sla_and_auto_assignment(isolated_test_environment, monkeypatch):
    """Auto-assigned grievance persists priority, sla_due_at, Assignment, and avoids duplicates."""
    citizen_id, _officer_id, dept_id = _seed_citizen_and_officer(isolated_test_environment)

    async def _fake_workflow(graph_input: dict) -> dict:
        return {
            "grievance_id": graph_input["grievance_id"],
            "policy_route": "AUTO_ASSIGN",
            "department_id": str(dept_id),
            "sensitive": False,
            "identity_hiding": False,
            "priority_result": {"priority": "HIGH", "priority_score": 75},
            "sla_result": {
                "sla_days": 5,
                "risk_band": "LOW",
                "sla_due_at": "2027-01-05T12:00:00+00:00",
            },
            "normalized_text_en": "Large pothole on Station Road",
            "sentiment": "negative",
            "ai_summary": "Road repair needed",
            "action_results": [{"action": "assign_department", "success": True, "actor_type": "AI_SYSTEM"}],
            "human_review_required": False,
            "trace_id": "trace-p3-1",
            "warnings": [],
        }

    import app.services.grievance as grievance_svc

    monkeypatch.setattr(grievance_svc, "run_grievance_workflow", _fake_workflow)

    async def _run():
        async with isolated_test_environment() as session:
            g = await submit_grievance(
                session,
                citizen_id=citizen_id,
                payload=GrievanceCreate(
                    idempotency_key="p3-auto-assign-001",
                    original_text="Large pothole on Station Road",
                    original_language="en",
                    category_id="C001",
                ),
            )
            assert g is not None
            assert g.status == "ASSIGNED"
            assert g.current_department_id == dept_id
            assert g.priority == "HIGH"
            assert g.priority_score == 75
            assert g.sla_days == 5
            assert g.sla_due_at is not None
            assert g.normalized_text_en == "Large pothole on Station Road"
            assert g.ai_summary == "Road repair needed"

            assignments = (
                await session.execute(
                    select(Assignment).where(Assignment.grievance_id == g.id)
                )
            ).scalars().all()
            assert len(assignments) == 1
            assert assignments[0].department_id == dept_id

    asyncio.run(_run())


@pytest.mark.asyncio
async def test_execute_action_never_fakes_success():
    """execute_action denies disallowed and unimplemented actions instead of faking success."""
    bad = await execute_action(
        action="delete_all_grievances",
        grievance_id=str(uuid4()),
        actor_type="AI_SYSTEM",
    )
    assert bad["success"] is False
    assert "action_not_allowed" in bad["error"]

    unimpl = await execute_action(
        action="send_mock_department_webhook",
        grievance_id=str(uuid4()),
        actor_type="AI_SYSTEM",
    )
    assert unimpl["success"] is False
    assert "action_not_implemented" in unimpl["error"]


def test_assignment_tools_persist_records_and_audit(isolated_test_environment):
    """assign_department_handler and assign_officer_handler persist DB state and AuditLog."""
    citizen_id, officer_id, dept_id = _seed_citizen_and_officer(isolated_test_environment)

    async def _run():
        async with isolated_test_environment() as session:
            g = Grievance(
                tracking_no=f"HF-P3-{uuid4().hex[:6].upper()}",
                citizen_id=citizen_id,
                original_text="Streetlight fault for tool test",
                status="SUBMITTED",
                workflow_state="PENDING",
            )
            session.add(g)
            await session.commit()
            g_id = g.id

        # Invalid UUID returns failure instead of fake success
        bad = await assign_department_handler(
            AssignDepartmentInput(grievance_id="not-a-uuid", department_id=str(dept_id), actor_id=str(officer_id))
        )
        assert bad["success"] is False

        # Officer assignment before department fails cleanly
        no_dept = await assign_officer_handler(
            AssignOfficerInput(grievance_id=str(g_id), officer_id=str(officer_id), actor_id=str(officer_id))
        )
        assert no_dept["success"] is False
        assert no_dept["error"] == "department_required_before_officer_assignment"

        # Department assignment succeeds and persists Assignment + AuditLog
        res_dept = await assign_department_handler(
            AssignDepartmentInput(
                grievance_id=str(g_id),
                department_id=str(dept_id),
                actor_id=str(officer_id),
                reason="Initial routing",
            )
        )
        assert res_dept["success"] is True
        assert res_dept["assignment_id"] is not None
        assert res_dept["audit_id"] is not None

        # Officer assignment succeeds and persists Assignment + AuditLog
        res_off = await assign_officer_handler(
            AssignOfficerInput(
                grievance_id=str(g_id),
                officer_id=str(officer_id),
                actor_id=str(officer_id),
                reason="Assigned duty officer",
            )
        )
        assert res_off["success"] is True
        assert res_off["assignment_id"] is not None

        async with isolated_test_environment() as session:
            g = (await session.execute(select(Grievance).where(Grievance.id == g_id))).scalar_one()
            assert g.current_department_id == dept_id
            assert g.current_officer_id == officer_id

            assignments = (
                await session.execute(select(Assignment).where(Assignment.grievance_id == g_id))
            ).scalars().all()
            assert len(assignments) == 2

            audits = (
                await session.execute(select(AuditLog).where(AuditLog.entity_id == str(g_id)))
            ).scalars().all()
            assert len(audits) >= 2

    asyncio.run(_run())


def test_e2e_real_workflow_persists_sla_priority_and_routing(isolated_test_environment):
    """End-to-end real LangGraph run persists priority, SLA due date, and valid routing state."""
    from fastapi.testclient import TestClient

    from app.api.deps import get_db
    from app.main import create_app
    from app.models.review import HumanReview

    _socket_app = create_app()
    e2e_app = _socket_app.other_asgi_app
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    e2e_app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(e2e_app)
    try:
        _citizen_id, _officer_id, _dept_id = _seed_citizen_and_officer(factory)
        now = datetime.now(UTC)

        # Ensure mock-dev-token profile exists for HTTP request
        async def _seed_dev():
            async with factory() as session:
                dev_id = UUID("00000000-0000-0000-0000-000000000001")
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) "
                        "VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": dev_id, "email": "citizen@demo.in"},
                )
                session.add(Profile(id=dev_id, email="citizen@demo.in", role="citizen", email_verified_at=now))
                session.add(
                    CitizenProfile(
                        id=dev_id,
                        profile_id=dev_id,
                        phone_e164="+919999999999",
                        phone_verified_at=now,
                        preferred_language="en",
                    )
                )
                await session.commit()

        asyncio.run(_seed_dev())

        resp = client.post(
            "/api/v1/grievances",
            headers={"Authorization": "Bearer mock-dev-token"},
            json={
                "idempotency_key": "p3-real-e2e-001",
                "original_text": "Major water pipe leak on Shivaji Chowk",
                "original_language": "en",
                "category_id": "C002",
            },
        )
        assert resp.status_code == 201
        created = resp.json()["data"]
        g_id = UUID(created["id"])

        # Priority and SLA due date must be computed and persisted by the real graph
        assert created["priority"] is not None
        assert created["sla_due_at"] is not None
        assert created["status"] in ("ASSIGNED", "IN_REVIEW")

        async def _verify_db():
            async with factory() as session:
                g = (await session.execute(select(Grievance).where(Grievance.id == g_id))).scalar_one()
                assert g.priority_score is not None
                assert g.sla_days is not None
                assert g.sla_due_at is not None

                if g.status == "ASSIGNED":
                    assert g.current_department_id is not None
                    assigns = (
                        await session.execute(select(Assignment).where(Assignment.grievance_id == g_id))
                    ).scalars().all()
                    assert len(assigns) == 1
                else:
                    reviews = (
                        await session.execute(select(HumanReview).where(HumanReview.grievance_id == g_id))
                    ).scalars().all()
                    assert len(reviews) == 1

        asyncio.run(_verify_db())
    finally:
        e2e_app.dependency_overrides.pop(get_db, None)
