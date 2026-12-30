"""Seed script: departments and grievance categories (Category Master).

Run: python -m scripts.seed_categories && python -m scripts.seed_departments
"""

from __future__ import annotations

import asyncio
import uuid

from app.database.session import get_session_factory
from app.models.grievance import GrievanceCategory
from app.models.user import Department


DEPARTMENTS = [
    {"code": "D001", "name": "Public Works", "jurisdiction": "All"},
    {"code": "D021", "name": "Road Inspection Cell", "jurisdiction": "Nanded"},
    {"code": "D031", "name": "Water Supply", "jurisdiction": "All"},
    {"code": "D041", "name": "Electricity Board", "jurisdiction": "All"},
    {"code": "D051", "name": "Garbage Collection", "jurisdiction": "All"},
    {"code": "D061", "name": "Health & Sanitation", "jurisdiction": "All"},
]

CATEGORIES = [
    # id, name, department_code, sla_days, sensitive, identity_hiding, allow_auto_resolve, priority_default
    ("C001", "Pothole / Road Damage", "D021", 5, False, False, True, "MEDIUM"),
    ("C002", "Water Leak / Pipe Burst", "D031", 3, False, False, True, "HIGH"),
    ("C003", "Streetlight Fault", "D041", 4, False, False, True, "MEDIUM"),
    ("C004", "Garbage Not Collected", "D051", 2, False, False, True, "LOW"),
    ("C005", "Drainage Blockage", "D031", 2, False, False, True, "MEDIUM"),
    ("C006", "Public Health Hazard", "D061", 1, True, False, False, "CRITICAL"),
    ("C007", "Encroachment", "D001", 7, False, True, False, "MEDIUM"),
    ("C008", "Noise Complaint", "D061", 3, False, False, True, "LOW"),
    ("C009", "Streetlight Pole Damage", "D041", 5, False, False, True, "MEDIUM"),
    ("C010", "Water Quality Issue", "D031", 2, True, False, False, "HIGH"),
]


async def seed_departments() -> None:
    factory = get_session_factory()
    async with factory() as session:
        from sqlalchemy import select

        for d in DEPARTMENTS:
            result = await session.execute(
                select(Department).where(Department.code == d["code"])
            )
            if result.scalar_one_or_none():
                continue
            session.add(
                Department(
                    id=uuid.uuid4(),
                    code=d["code"],
                    name=d["name"],
                    jurisdiction=d["jurisdiction"],
                )
            )
        await session.commit()
    print("Departments seeded.")


async def seed_categories() -> None:
    factory = get_session_factory()
    async with factory() as session:
        from sqlalchemy import select

        # Load departments by code
        dept_map: dict[str, uuid.UUID] = {}
        result = await session.execute(select(Department))
        for d in result.scalars().all():
            dept_map[d.code] = d.id

        for cat in CATEGORIES:
            cat_id, name, dept_code, sla_days, sensitive, identity_hiding, auto_resolve, priority = cat
            result = await session.execute(
                select(GrievanceCategory).where(GrievanceCategory.id == cat_id)
            )
            if result.scalar_one_or_none():
                continue
            session.add(
                GrievanceCategory(
                    id=cat_id,
                    name=name,
                    department_id=dept_map.get(dept_code),
                    sla_days=sla_days,
                    sensitive=sensitive,
                    identity_hiding=identity_hiding,
                    allow_auto_resolve=auto_resolve,
                    priority_default=priority,
                )
            )
        await session.commit()
    print("Categories seeded.")


async def main() -> None:
    await seed_departments()
    await seed_categories()


if __name__ == "__main__":
    asyncio.run(main())
