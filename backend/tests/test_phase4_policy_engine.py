"""Comprehensive Phase 4 tests for Extension 1: Live Policy Engine."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.agents.rule_based.policy import check_answers, effective_policy
from app.api.deps import get_db
from app.main import create_app
from app.models.grievance import (
    Grievance,
    GrievanceCategory,
    PolicyEvaluation,
    PolicyVersion,
    WorkOrder,
)
from app.models.user import CitizenProfile, Department, Profile
from app.policy.activation import (
    activate_policy_update,
    parse_policy_files,
    validate_policy_update,
)

_socket_app = create_app()
app = _socket_app.other_asgi_app


@pytest.fixture(autouse=True)
def _override_phase4_policy_db(isolated_test_environment):
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


def _valid_bundle(
    *,
    dept_code: str = "D001",
    dept_name: str = "Public Works",
    sla_days: int = 5,
    extra_field: str = "",
) -> dict[str, str]:
    fields_csv = "category_id,field_name,field_type,required\nroad_repair,landmark,text,true\n"
    if extra_field:
        fields_csv += f"road_repair,{extra_field},text,true\n"
    return {
        "departments.csv": f"code,name,jurisdiction\n{dept_code},{dept_name},District\n",
        "fields.csv": fields_csv,
        "rules.csv": (
            "rule_id,category_id,taluka,department_code,sla_days,review_required,evidence_mode,escalation_hours,required_fields\n"
            f"R001,road_repair,Nanded,{dept_code},{sla_days},false,paired_photos,\"24,12\",landmark\n"
        ),
        "cases.csv": "case_id,text\nC001,ignored test case\n",
    }


@pytest.mark.asyncio
async def test_policy_parsing_and_validation_errors() -> None:
    # 1. Valid bundle (ignores cases.csv)
    parsed = await parse_policy_files(_valid_bundle())
    assert parsed["errors"] == []
    assert len(parsed["departments"]) == 1
    assert len(parsed["fields"]) == 1
    assert len(parsed["rules"]) == 1

    # 2. Invalid CSV / missing columns
    bad_csv = await parse_policy_files({"departments.csv": "wrong_col\nD1\n"})
    assert bad_csv["errors"][0]["code"] == "missing_columns"

    # 3. Duplicate IDs
    dup_bundle = _valid_bundle()
    dup_bundle["rules.csv"] += "R001,water_supply,Nanded,D001,3,false,none,12,\n"
    dup_parsed = await parse_policy_files(dup_bundle)
    valid, errs = await validate_policy_update(dup_parsed)
    assert valid is False
    assert any(e["code"] == "duplicate_id" and e["line"] == 3 for e in errs)

    # 4. Unknown department
    unk_dept = _valid_bundle()
    unk_dept["rules.csv"] = "rule_id,category_id,taluka,department_code,sla_days\nR1,road_repair,Nanded,D999,4\n"
    valid_d, errs_d = await validate_policy_update(await parse_policy_files(unk_dept))
    assert valid_d is False
    assert any(e["code"] == "unknown_department" for e in errs_d)

    # 5. Unknown policy field
    unk_fld = _valid_bundle()
    unk_fld["rules.csv"] = "rule_id,category_id,taluka,department_code,sla_days,required_fields\nR1,road_repair,Nanded,D001,4,floor_number\n"
    valid_f, errs_f = await validate_policy_update(await parse_policy_files(unk_fld))
    assert valid_f is False
    assert any(e["code"] == "unknown_field" for e in errs_f)

    # 6. Unsafe closure on protected category
    unsafe = _valid_bundle()
    unsafe["rules.csv"] = "rule_id,category_id,taluka,department_code,sla_days,protected,allow_auto_resolve\nR1,harassment,,D001,2,true,true\n"
    valid_u, errs_u = await validate_policy_update(await parse_policy_files(unsafe))
    assert valid_u is False
    assert any(e["code"] == "unsafe_closure" for e in errs_u)

    # 7. Invalid sla_days and effective date range
    bad_vals = _valid_bundle()
    bad_vals["rules.csv"] = "rule_id,category_id,taluka,department_code,sla_days,effective_from,effective_to\nR1,road_repair,,D001,0,2026-12-31,2026-12-01\n"
    valid_v, errs_v = await validate_policy_update(await parse_policy_files(bad_vals))
    assert valid_v is False
    assert any(e["code"] == "invalid_threshold" for e in errs_v)
    assert any(e["code"] == "invalid_effective_date" for e in errs_v)


@pytest.mark.asyncio
async def test_policy_activation_lifecycle_idempotency_rollback_and_reevaluation(
    isolated_test_environment,
) -> None:
    factory = isolated_test_environment
    admin_id = UUID("00000000-0000-0000-0000-000000000004")
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")

    async with factory() as session:
        now = datetime.now(UTC)
        for uid, email in ((admin_id, "admin@demo.in"), (citizen_id, "citizen@demo.in")):
            await session.execute(
                text("INSERT INTO auth.users (id, email) VALUES (:id, :email) ON CONFLICT (id) DO NOTHING"),
                {"id": uid, "email": email},
            )
        session.add_all(
            [
                Profile(id=admin_id, email="admin@demo.in", role="admin", email_verified_at=now),
                Profile(id=citizen_id, email="citizen@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=citizen_id,
                    profile_id=citizen_id,
                    phone_e164="+919999999001",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
            ]
        )
        dept = (
            await session.execute(select(Department).where(Department.code == "D001"))
        ).scalar_one_or_none()
        if dept is None:
            dept = Department(code="D001", name="Public Works")
            session.add(dept)
            await session.flush()

        cat_rr = (
            await session.execute(
                select(GrievanceCategory).where(GrievanceCategory.id == "road_repair")
            )
        ).scalar_one_or_none()
        if cat_rr is None:
            session.add(
                GrievanceCategory(
                    id="road_repair",
                    name="Road Repair",
                    department_id=dept.id,
                    sla_days=5,
                    sensitive=False,
                    identity_hiding=False,
                    allow_auto_resolve=True,
                )
            )
            await session.flush()
        open_g_id = uuid4()
        closed_g_id = uuid4()
        open_g = Grievance(
            id=open_g_id,
            tracking_no="HF-OPEN-1",
            citizen_id=citizen_id,
            category_id="road_repair",
            current_department_id=dept.id,
            original_text="Pothole on station road",
            taluka="Nanded",
            status="SUBMITTED",
            submitted_at=now,
        )
        old_wo = WorkOrder(
            grievance_id=open_g_id,
            department_id=dept.id,
            status="CREATED",
            instructions="Initial D001 assignment",
        )
        closed_g = Grievance(
            id=closed_g_id,
            tracking_no="HF-CLOSED-1",
            citizen_id=citizen_id,
            category_id="road_repair",
            original_text="Old resolved pothole",
            taluka="Nanded",
            status="RESOLVED",
            submitted_at=now,
        )
        session.add_all([open_g, old_wo, closed_g])
        await session.commit()

        existing_versions = (await session.execute(select(PolicyVersion))).scalars().all()
        base_ver_num = max(
            (int(v.version_label[1:]) for v in existing_versions if v.version_label.startswith("V") and v.version_label[1:].isdigit()),
            default=0,
        )

        # V1 activation
        p1 = await parse_policy_files(_valid_bundle(dept_code="D001", sla_days=5))
        r1 = await activate_policy_update(p1, actor_id=str(admin_id), db=session)
        assert r1["activated"] is True
        assert r1["version"] == f"V{base_ver_num + 1}"
        assert r1["reevaluated_cases"] == 1  # only open case

        # Duplicate identical content -> already active
        r1_dup = await activate_policy_update(p1, actor_id=str(admin_id), db=session)
        assert r1_dup["already_active"] is True
        assert r1_dup["version"] == r1["version"]

        # V2 activation with new department and sla_days=4
        alt_dept_code = f"D{uuid4().hex[:5].upper()}"
        p2 = await parse_policy_files(_valid_bundle(dept_code=alt_dept_code, dept_name="Road Cell", sla_days=4))
        r2 = await activate_policy_update(p2, actor_id=str(admin_id), db=session)
        assert r2["activated"] is True
        assert r2["version"] == f"V{base_ver_num + 2}"

        # Failed V3 preserves V2 active
        bad_p3 = await parse_policy_files(
            {
                "departments.csv": f"code,name\n{alt_dept_code},Road Cell\n",
                "fields.csv": "category_id,field_name\n",
                "rules.csv": "rule_id,category_id,department_code\nR1,road_repair,D999\n",
            }
        )
        r3_bad = await activate_policy_update(bad_p3, actor_id=str(admin_id), db=session)
        assert r3_bad["activated"] is False

        # Valid V3
        p3 = await parse_policy_files(_valid_bundle(dept_code=alt_dept_code, dept_name="Road Cell", sla_days=2, extra_field="access_blocked"))
        r3 = await activate_policy_update(p3, actor_id=str(admin_id), db=session)
        assert r3["version"] == f"V{base_ver_num + 3}"

        # Policy propagation in effective_policy() and check_answers()
        eff = await effective_policy(category_id="road_repair", taluka="Nanded", db=session)
        assert eff["policy_version"] == r3["version"]
        assert eff["sla_days"] == 2

        missing, _invalid = await check_answers(category_id="road_repair", answers={"landmark": "Gate"}, db=session)
        assert "access_blocked" in missing

        # Open-case PolicyEvaluation history has V1, V2, V3; closed case has 0
        evals_open = (
            await session.execute(select(PolicyEvaluation).where(PolicyEvaluation.grievance_id == open_g_id))
        ).scalars().all()
        evals_closed = (
            await session.execute(select(PolicyEvaluation).where(PolicyEvaluation.grievance_id == closed_g_id))
        ).scalars().all()
        assert len(evals_open) == 3
        assert len(evals_closed) == 0

        versions = (await session.execute(select(PolicyVersion))).scalars().all()
        active_versions = [v for v in versions if v.status == "active"]
        assert len(active_versions) == 1
        assert active_versions[0].version_label == r3["version"]

        # Old D001 work order received stop notice and new dept received a new work order
        work_orders = (
            await session.execute(select(WorkOrder).where(WorkOrder.grievance_id == open_g_id))
        ).scalars().all()
        assert any(w.status == "STOPPED" and "Stop notice" in (w.instructions or "") for w in work_orders)
        assert any(w.status == "CREATED" and r2["version"] in (w.instructions or "") for w in work_orders)

        # Simulated commit failure mid-activation invokes db.rollback() cleanly
        orig_commit = session.commit
        orig_rollback = session.rollback
        rollback_calls = {"count": 0}

        async def _failing_commit() -> None:
            raise RuntimeError("simulated DB commit failure")

        async def _spied_rollback() -> None:
            rollback_calls["count"] += 1
            await orig_rollback()

        session.commit = _failing_commit  # type: ignore[method-assign]
        session.rollback = _spied_rollback  # type: ignore[method-assign]
        p4 = await parse_policy_files(_valid_bundle(dept_code="D099", dept_name="Rolled Back Dept", sla_days=9))
        with pytest.raises(RuntimeError, match="simulated DB commit failure"):
            await activate_policy_update(p4, actor_id=str(admin_id), db=session)
        session.commit = orig_commit  # type: ignore[method-assign]
        session.rollback = orig_rollback  # type: ignore[method-assign]

        assert rollback_calls["count"] == 1


@pytest.mark.asyncio
async def test_concurrent_activation_and_api_authorization(isolated_test_environment) -> None:
    factory = isolated_test_environment
    admin_id = UUID("00000000-0000-0000-0000-000000000004")
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")

    async with factory() as session:
        now = datetime.now(UTC)
        for uid, email in ((admin_id, "admin@demo.in"), (citizen_id, "citizen@demo.in")):
            await session.execute(
                text("INSERT INTO auth.users (id, email) VALUES (:id, :email) ON CONFLICT (id) DO NOTHING"),
                {"id": uid, "email": email},
            )
        session.add_all(
            [
                Profile(id=admin_id, email="admin@demo.in", role="admin", email_verified_at=now),
                Profile(id=citizen_id, email="citizen@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=citizen_id,
                    profile_id=citizen_id,
                    phone_e164="+919999999001",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
            ]
        )
        dept_d001 = (
            await session.execute(select(Department).where(Department.code == "D001"))
        ).scalar_one_or_none()
        if dept_d001 is None:
            dept_d001 = Department(code="D001", name="Public Works")
            session.add(dept_d001)
            await session.flush()

        cat_rr = (
            await session.execute(
                select(GrievanceCategory).where(GrievanceCategory.id == "road_repair")
            )
        ).scalar_one_or_none()
        if cat_rr is None:
            session.add(
                GrievanceCategory(
                    id="road_repair",
                    name="Road Repair",
                    department_id=dept_d001.id,
                    sla_days=5,
                    sensitive=False,
                    identity_hiding=False,
                    allow_auto_resolve=True,
                )
            )
            await session.flush()
        await session.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        # Unauthorized activation via API (citizen token) -> 403
        res_unauth = await ac.post(
            "/api/v1/policy/activate",
            headers={"Authorization": "Bearer mock-dev-token"},
            json={"files": _valid_bundle()},
        )
        assert res_unauth.status_code == 403

        # Authorized admin activation via API
        res_ok = await ac.post(
            "/api/v1/policy/activate",
            headers={"Authorization": "Bearer mock-admin-token"},
            json={"files": _valid_bundle()},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["data"]["activated"] is True

    # Concurrent activation safety using separate sessions
    async def _run_concurrent(sla: int) -> dict:
        async with factory() as s:
            parsed = await parse_policy_files(_valid_bundle(sla_days=sla))
            return await activate_policy_update(parsed, actor_id=str(admin_id), db=s)

    c1, c2 = await asyncio.gather(_run_concurrent(6), _run_concurrent(7))
    assert c1["activated"] is True
    assert c2["activated"] is True

    async with factory() as s:
        active = (
            await s.execute(select(PolicyVersion).where(PolicyVersion.status == "active"))
        ).scalars().all()
        assert len(active) == 1
