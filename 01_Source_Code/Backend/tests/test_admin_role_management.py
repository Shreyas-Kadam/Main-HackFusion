"""Tests for audited admin role management (PATCH /api/v1/admin/users/{user_id}/role)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.deps import _get_jwk_client
from app.config.settings import get_settings
from app.main import app as socket_app
from app.models.audit import AuditLog
from app.models.user import Department, Profile

_ISSUER_BASE = "https://example-project.supabase.co"
_JWKS_URL = f"{_ISSUER_BASE}/auth/v1/.well-known/jwks.json"


async def _seed_department(factory, *, code: str, name: str, is_active: bool = True) -> Department:
    async with factory() as session:
        existing = (
            await session.execute(select(Department).where(Department.code == code))
        ).scalar_one_or_none()
        if existing is not None:
            existing.is_active = is_active
            session.add(existing)
            await session.commit()
            return existing
        dept = Department(code=code, name=name, is_active=is_active)
        session.add(dept)
        await session.commit()
        return dept


async def _seed_citizen_profile(factory, email: str = "real.user@example.com") -> Profile:
    async with factory() as session:
        profile = Profile(
            id=uuid4(),
            email=email,
            display_name="Real User",
            role="citizen",
            email_verified_at=datetime.now(UTC),
        )
        session.add(profile)
        await session.commit()
        return profile


@pytest.mark.asyncio
async def test_role_update_requires_admin_authorization(isolated_test_environment):
    """Unauthenticated callers get 401; citizens, duty officers, and senior officers get 403."""
    factory = isolated_test_environment
    target = await _seed_citizen_profile(factory)
    transport = ASGITransport(app=socket_app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        unauth = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            json={"role": "admin"},
        )
        assert unauth.status_code == 401

        for tok in ("mock-dev-token", "mock-officer-token", "mock-senior-token"):
            denied = await client.patch(
                f"/api/v1/admin/users/{target.id}/role",
                headers={"Authorization": f"Bearer {tok}"},
                json={"role": "admin"},
            )
            assert denied.status_code == 403


@pytest.mark.asyncio
async def test_role_update_validation_guards(isolated_test_environment):
    """Enforce missing user (404), self-demotion (400), and valid active department checks."""
    factory = isolated_test_environment
    target = await _seed_citizen_profile(factory)
    inactive_dept = await _seed_department(
        factory,
        code="INACTIVE_TEST",
        name="Inactive Dept",
        is_active=False,
    )
    transport = ASGITransport(app=socket_app)
    headers = {"Authorization": "Bearer mock-admin-token"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Ensure admin profile row exists first
        me_admin = await client.get("/api/v1/me", headers=headers)
        admin_id = me_admin.json()["data"]["profile"]["id"]

        # Self-demotion blocked
        self_demote = await client.patch(
            f"/api/v1/admin/users/{admin_id}/role",
            headers=headers,
            json={"role": "citizen"},
        )
        assert self_demote.status_code == 400
        assert self_demote.json()["detail"] == "cannot_demote_self"

        # Unknown user -> 404
        missing_user = await client.patch(
            f"/api/v1/admin/users/{uuid4()}/role",
            headers=headers,
            json={"role": "admin"},
        )
        assert missing_user.status_code == 404
        assert missing_user.json()["detail"] == "user_not_found"

        # Officer without department_id -> 400
        no_dept = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={"role": "officer"},
        )
        assert no_dept.status_code == 400
        assert no_dept.json()["detail"] == "department_id_required"

        # Invalid UUID department_id -> 400
        bad_dept = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={"role": "officer", "department_id": "not-a-uuid"},
        )
        assert bad_dept.status_code == 400
        assert bad_dept.json()["detail"] == "invalid_department_id"

        # Missing department -> 404
        missing_dept = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={"role": "officer", "department_id": str(uuid4())},
        )
        assert missing_dept.status_code == 404
        assert missing_dept.json()["detail"] == "department_not_found"

        # Inactive department -> 400
        inactive = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={"role": "officer", "department_id": str(inactive_dept.id)},
        )
        assert inactive.status_code == 400
        assert inactive.json()["detail"] == "department_inactive"


@pytest.mark.asyncio
async def test_promote_update_and_demote_with_audit_logs(isolated_test_environment):
    """Lifecycle: citizen -> duty officer -> senior officer -> citizen with audit trail."""
    factory = isolated_test_environment
    target = await _seed_citizen_profile(factory, email="staff.candidate@example.com")
    dept_a = await _seed_department(factory, code="DEPT_A", name="Department A")
    dept_b = await _seed_department(factory, code="DEPT_B", name="Department B")
    transport = ASGITransport(app=socket_app)
    headers = {"Authorization": "Bearer mock-admin-token"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Promote citizen -> duty officer (least-privilege defaults)
        promo = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={
                "role": "officer",
                "department_id": str(dept_a.id),
                "reason": "Appointed duty officer",
            },
        )
        assert promo.status_code == 200
        body = promo.json()
        assert body["role"] == "officer"
        assert body["officer_profile"] == {
            "id": str(target.id),
            "department_id": str(dept_a.id),
            "officer_level": "duty",
            "can_review_sensitive": False,
            "is_department_head": False,
        }

        officers_res = await client.get("/api/v1/officers", headers=headers)
        assert officers_res.status_code == 200
        assert any(o["profile_id"] == str(target.id) for o in officers_res.json()["data"]["items"])

        # 2. Promote duty -> senior officer in dept_b
        senior = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={
                "role": "officer",
                "department_id": str(dept_b.id),
                "officer_level": "senior",
                "can_review_sensitive": True,
                "is_department_head": True,
                "reason": "Promoted to department head",
            },
        )
        assert senior.status_code == 200
        assert senior.json()["officer_profile"]["department_id"] == str(dept_b.id)
        assert senior.json()["officer_profile"]["officer_level"] == "senior"
        assert senior.json()["officer_profile"]["can_review_sensitive"] is True
        assert senior.json()["officer_profile"]["is_department_head"] is True

        # 3. Demote back to citizen -> OfficerProfile removed, hidden from /officers
        demote = await client.patch(
            f"/api/v1/admin/users/{target.id}/role",
            headers=headers,
            json={"role": "citizen", "reason": "Left office"},
        )
        assert demote.status_code == 200
        assert demote.json()["role"] == "citizen"
        assert demote.json()["officer_profile"] is None

        officers_after = await client.get("/api/v1/officers", headers=headers)
        assert officers_after.status_code == 200
        assert not any(o["profile_id"] == str(target.id) for o in officers_after.json()["data"]["items"])

    # Verify append-only audit logs recorded all 3 transitions
    async with factory() as session:
        logs = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.entity_type == "profile",
                    AuditLog.entity_id == str(target.id),
                )
            )
        ).scalars().all()
        assert len(logs) == 3
        assert all(log.action == "manage_officers" for log in logs)
        assert all(log.outcome == "SUCCESS" for log in logs)
        reasons = {log.reason for log in logs}
        assert reasons == {
            "Appointed duty officer",
            "Promoted to department head",
            "Left office",
        }


@pytest.mark.asyncio
async def test_real_supabase_user_promoted_to_senior_officer_end_to_end(
    isolated_test_environment,
    monkeypatch: pytest.MonkeyPatch,
):
    """A real ES256 Supabase citizen promoted via API immediately sees role=officer on /me."""
    factory = isolated_test_environment
    dept = await _seed_department(factory, code="REAL_DEPT", name="Real Dept")

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("SUPABASE_URL", _ISSUER_BASE)
    monkeypatch.setenv("SUPABASE_JWKS_URL", _JWKS_URL)
    get_settings.cache_clear()
    _get_jwk_client.cache_clear()

    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key()
    user_id = str(uuid4())
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": user_id,
            "email": "real.officer@example.com",
            "email_confirmed_at": now.isoformat(),
            "aud": "authenticated",
            "iss": f"{_ISSUER_BASE}/auth/v1",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        priv,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    fake_jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=pub))
    with patch("app.api.deps._get_jwk_client", return_value=fake_jwks):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            me1 = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
            assert me1.status_code == 200
            assert me1.json()["data"]["profile"]["role"] == "citizen"
            assert me1.json()["data"]["needs_phone_verification"] is True

            promo = await client.patch(
                f"/api/v1/admin/users/{user_id}/role",
                headers={"Authorization": "Bearer mock-admin-token"},
                json={
                    "role": "officer",
                    "department_id": str(dept.id),
                    "officer_level": "senior",
                    "can_review_sensitive": True,
                    "is_department_head": True,
                },
            )
            assert promo.status_code == 200

            me2 = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
            assert me2.status_code == 200
            assert me2.json()["data"]["profile"]["role"] == "officer"
            assert me2.json()["data"]["needs_phone_verification"] is False
