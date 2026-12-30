"""Seed demo data: citizen profile, officer profiles, sample grievances."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from app.database.session import get_session_factory
from app.models.grievance import Grievance, GrievanceStatusHistory
from app.models.user import CitizenProfile, OfficerProfile, Profile

# Stable dev profile IDs matching Supabase auth users created via admin API.
CITIZEN_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
OFFICER_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
SENIOR_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")
ADMIN_ID = uuid.UUID("00000000-0000-0000-0000-000000000004")


async def seed_demo_data() -> None:
    factory = get_session_factory()
    async with factory() as session:
        from sqlalchemy import select

        # Demo citizen (matches Supabase auth user)
        existing = await session.execute(select(Profile).where(Profile.id == CITIZEN_ID))
        if existing.scalar_one_or_none() is None:
            citizen = Profile(
                id=CITIZEN_ID,
                email="citizen@demo.in",
                display_name="Demo Citizen",
                role="citizen",
                email_verified_at=datetime.now(UTC),
            )
            session.add(citizen)
            citizen_profile = CitizenProfile(
                id=CITIZEN_ID,
                profile_id=CITIZEN_ID,
                phone_e164="+919999999999",
                phone_verified_at=datetime.now(UTC),
                preferred_language="en",
            )
            session.add(citizen_profile)

        # Demo officer (duty, Public Works)
        existing = await session.execute(select(Profile).where(Profile.id == OFFICER_ID))
        if existing.scalar_one_or_none() is None:
            officer = Profile(
                id=OFFICER_ID,
                email="officer@demo.in",
                display_name="Demo Duty Officer",
                role="officer",
                email_verified_at=datetime.now(UTC),
            )
            session.add(officer)
            session.add(
                OfficerProfile(
                    id=OFFICER_ID,
                    profile_id=OFFICER_ID,
                    department_id=None,
                    can_review_sensitive=False,
                    is_department_head=False,
                    officer_level="duty",
                )
            )

        # Demo senior officer (can review sensitive)
        existing = await session.execute(select(Profile).where(Profile.id == SENIOR_ID))
        if existing.scalar_one_or_none() is None:
            senior = Profile(
                id=SENIOR_ID,
                email="senior@demo.in",
                display_name="Demo Senior Officer",
                role="officer",
                email_verified_at=datetime.now(UTC),
            )
            session.add(senior)
            session.add(
                OfficerProfile(
                    id=SENIOR_ID,
                    profile_id=SENIOR_ID,
                    department_id=None,
                    can_review_sensitive=True,
                    is_department_head=True,
                    officer_level="senior",
                )
            )

        # Demo admin
        existing = await session.execute(select(Profile).where(Profile.id == ADMIN_ID))
        if existing.scalar_one_or_none() is None:
            admin = Profile(
                id=ADMIN_ID,
                email="admin@demo.in",
                display_name="Demo Admin",
                role="admin",
                email_verified_at=datetime.now(UTC),
            )
            session.add(admin)

        await session.flush()

        # Link officers to Public Works department (D001)
        from sqlalchemy import select

        from app.models.user import Department

        result = await session.execute(select(Department).where(Department.code == "D001"))
        pw_dept = result.scalar_one_or_none()
        if pw_dept:
            for oid in (OFFICER_ID, SENIOR_ID):
                op_result = await session.execute(
                    select(OfficerProfile).where(OfficerProfile.profile_id == oid)
                )
                op = op_result.scalar_one_or_none()
                if op:
                    op.department_id = pw_dept.id

        await session.commit()

        # Sample grievance
        sample = Grievance(
            tracking_no="HF-20261229-DEMO01",
            citizen_id=CITIZEN_ID,
            category_id="C001",
            original_text="Pothole on Main Street near the bus stop causing traffic issues for three days.",
            normalized_text_en="Pothole on Main Street near the bus stop causing traffic issues for three days.",
            original_language="en",
            taluka="Nanded",
            locality="Main Street",
            status="SUBMITTED",
            workflow_state="PENDING",
            priority="MEDIUM",
            priority_score=50,
            sensitive=False,
            identity_hiding=False,
            sla_days=5,
            sla_due_at=datetime.now(UTC) + timedelta(days=5),
            current_department_id=pw_dept.id if pw_dept else None,
        )
        session.add(sample)
        await session.flush()

        # Status history
        session.add(
            GrievanceStatusHistory(
                grievance_id=sample.id,
                from_status=None,
                to_status="SUBMITTED",
                actor_type="SYSTEM",
                actor_id=None,
                note="Initial submission",
            )
        )
        await session.commit()

    print("Demo data seeded.")


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
