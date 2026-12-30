"""Seed demo data: citizen profile, officer profiles, sample grievances."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from app.database.session import get_session_factory
from app.models.grievance import Grievance, GrievanceStatusHistory
from app.models.user import CitizenProfile, OfficerProfile, Profile


async def seed_demo_data() -> None:
    factory = get_session_factory()
    async with factory() as session:
        # Demo citizen
        citizen_profile_id = uuid.uuid4()
        citizen = Profile(
            id=citizen_profile_id,
            email="citizen@demo.in",
            display_name="Demo Citizen",
            role="citizen",
            email_verified_at=datetime.now(timezone.utc),
        )
        session.add(citizen)
        citizen_profile = CitizenProfile(
            id=citizen_profile_id,
            profile_id=citizen_profile_id,
            phone_e164="+919999999999",
            phone_verified_at=datetime.now(timezone.utc),
            preferred_language="en",
        )
        session.add(citizen_profile)

        # Demo officer (duty, Public Works)
        officer_profile_id = uuid.uuid4()
        officer = Profile(
            id=officer_profile_id,
            email="officer@demo.in",
            display_name="Demo Duty Officer",
            role="officer",
        )
        session.add(officer)
        session.add(
            OfficerProfile(
                id=officer_profile_id,
                profile_id=officer_profile_id,
                department_id=None,  # set after departments seeded
                can_review_sensitive=False,
                is_department_head=False,
                officer_level="duty",
            )
        )

        # Demo senior officer (can review sensitive)
        senior_profile_id = uuid.uuid4()
        senior = Profile(
            id=senior_profile_id,
            email="senior@demo.in",
            display_name="Demo Senior Officer",
            role="officer",
        )
        session.add(senior)
        session.add(
            OfficerProfile(
                id=senior_profile_id,
                profile_id=senior_profile_id,
                department_id=None,
                can_review_sensitive=True,
                is_department_head=True,
                officer_level="senior",
            )
        )

        await session.flush()

        # Link officer to Public Works department (D001)
        from sqlalchemy import select
        from app.models.user import Department

        result = await session.execute(select(Department).where(Department.code == "D001"))
        pw_dept = result.scalar_one_or_none()
        if pw_dept:
            # Update officer department
            op_result = await session.execute(
                select(OfficerProfile).where(OfficerProfile.profile_id == officer_profile_id)
            )
            op = op_result.scalar_one_or_none()
            if op:
                op.department_id = pw_dept.id

        await session.commit()

        # Sample grievance
        sample = Grievance(
            tracking_no="HF-20261229-DEMO01",
            citizen_id=citizen_profile_id,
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
            sla_due_at=datetime.now(timezone.utc) + timedelta(days=5),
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
