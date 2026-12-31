"""Tests for Supabase JWT authentication, provisioning, and phone onboarding."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient

from app.api.deps import _get_jwk_client
from app.config.settings import get_settings
from app.main import app as socket_app
from app.realtime.auth import authenticate_socket
from app.services.auth import ensure_profile_from_google

_ISSUER_BASE = "https://example-project.supabase.co"
_JWKS_URL = f"{_ISSUER_BASE}/auth/v1/.well-known/jwks.json"


def _make_es256_keypair():
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    return private_key, public_key


def _sign_jwt(private_key, claims: dict) -> str:
    now = datetime.now(UTC)
    payload = {
        "aud": "authenticated",
        "iss": f"{_ISSUER_BASE}/auth/v1",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
        **claims,
    }
    return jwt.encode(payload, private_key, algorithm="ES256", headers={"kid": "test-kid"})


def _configure_supabase_env(monkeypatch: pytest.MonkeyPatch, *, app_env="development", demo_mode="true"):
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("DEMO_MODE", demo_mode)
    monkeypatch.setenv("SUPABASE_URL", _ISSUER_BASE)
    monkeypatch.setenv("SUPABASE_JWKS_URL", _JWKS_URL)
    get_settings.cache_clear()
    _get_jwk_client.cache_clear()


class _FakeJWKClient:
    def __init__(self, public_key):
        self._public_key = public_key

    def get_signing_key_from_jwt(self, token: str):
        return SimpleNamespace(key=self._public_key)


@pytest.mark.asyncio
async def test_supabase_jwt_provisions_citizen_and_completes_phone_onboarding(
    monkeypatch: pytest.MonkeyPatch,
):
    """A verified ES256 Supabase JWT provisions a citizen and allows phone verification."""
    _configure_supabase_env(monkeypatch)
    priv, pub = _make_es256_keypair()
    user_id = str(uuid4())
    token = _sign_jwt(
        priv,
        {
            "sub": user_id,
            "email": "new.citizen@example.com",
            "email_confirmed_at": datetime.now(UTC).isoformat(),
            "user_metadata": {"full_name": "Asha Citizen", "role": "admin"},
        },
    )

    with patch("app.api.deps._get_jwk_client", return_value=_FakeJWKClient(pub)):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            me_res = await client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_res.status_code == 200
            data = me_res.json()["data"]
            assert data["profile"]["id"] == user_id
            assert data["profile"]["email"] == "new.citizen@example.com"
            assert data["profile"]["display_name"] == "Asha Citizen"
            # Must never elevate role from user_metadata
            assert data["profile"]["role"] == "citizen"
            assert data["profile"]["email_verified_at"] is not None
            assert data["needs_phone_verification"] is True

            # Phone onboarding must reuse the existing Profile (no PK collision)
            start_res = await client.post(
                "/api/v1/me/phone/start",
                headers={"Authorization": f"Bearer {token}"},
                json={"phone_e164": "+919811112222"},
            )
            assert start_res.status_code == 200
            assert start_res.json()["provider"] == "mock"

            verify_res = await client.post(
                "/api/v1/me/phone/verify",
                headers={"Authorization": f"Bearer {token}"},
                json={"phone_e164": "+919811112222", "otp": "123456"},
            )
            assert verify_res.status_code == 200
            assert verify_res.json()["status"] == "verified"

            me_after = await client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_after.status_code == 200
            assert me_after.json()["data"]["needs_phone_verification"] is False


@pytest.mark.asyncio
async def test_supabase_jwt_does_not_trust_user_metadata_email_verified(
    monkeypatch: pytest.MonkeyPatch,
):
    """user_metadata.email_verified is user-editable and must not set email_verified_at."""
    _configure_supabase_env(monkeypatch)
    priv, pub = _make_es256_keypair()
    user_id = str(uuid4())
    token_unverified = _sign_jwt(
        priv,
        {
            "sub": user_id,
            "email": "spoof@example.com",
            "user_metadata": {"email_verified": True, "full_name": "Spoofer"},
        },
    )
    token_confirmed = _sign_jwt(
        priv,
        {
            "sub": user_id,
            "email": "spoof@example.com",
            "email_confirmed_at": datetime.now(UTC).isoformat(),
        },
    )

    with patch("app.api.deps._get_jwk_client", return_value=_FakeJWKClient(pub)):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res1 = await client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {token_unverified}"},
            )
            assert res1.status_code == 200
            assert res1.json()["data"]["profile"]["email_verified_at"] is None

            # Later trusted confirmation updates email_verified_at
            res2 = await client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {token_confirmed}"},
            )
            assert res2.status_code == 200
            verified_at = res2.json()["data"]["profile"]["email_verified_at"]
            assert verified_at is not None

            # Subsequent login without claim must not downgrade email_verified_at
            res3 = await client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {token_unverified}"},
            )
            assert res3.status_code == 200
            assert res3.json()["data"]["profile"]["email_verified_at"] == verified_at


@pytest.mark.asyncio
async def test_duplicate_phone_claim_is_rejected(monkeypatch: pytest.MonkeyPatch):
    """A second Supabase citizen cannot claim a phone number already owned by another user."""
    _configure_supabase_env(monkeypatch)
    priv, pub = _make_es256_keypair()
    token_a = _sign_jwt(
        priv,
        {"sub": str(uuid4()), "email": "a@example.com", "email_confirmed_at": datetime.now(UTC).isoformat()},
    )
    token_b = _sign_jwt(
        priv,
        {"sub": str(uuid4()), "email": "b@example.com", "email_confirmed_at": datetime.now(UTC).isoformat()},
    )

    with patch("app.api.deps._get_jwk_client", return_value=_FakeJWKClient(pub)):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token_a}"})
            await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token_b}"})

            ok_a = await client.post(
                "/api/v1/me/phone/verify",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"phone_e164": "+919822223333", "otp": "123456"},
            )
            assert ok_a.status_code == 200

            dup_b = await client.post(
                "/api/v1/me/phone/verify",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"phone_e164": "+919822223333", "otp": "123456"},
            )
            assert dup_b.status_code == 400
            assert "phone_number_already_claimed" in dup_b.json()["error"]["message"]


@pytest.mark.asyncio
async def test_anonymous_and_invalid_supabase_jwts_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
):
    """Anonymous users, wrong issuer, wrong audience, and bad signatures must be denied."""
    _configure_supabase_env(monkeypatch)
    priv, pub = _make_es256_keypair()
    other_priv, _ = _make_es256_keypair()

    anon_token = _sign_jwt(priv, {"sub": str(uuid4()), "is_anonymous": True, "email": "x@example.com"})
    wrong_iss = _sign_jwt(priv, {"sub": str(uuid4()), "iss": "https://evil.supabase.co/auth/v1"})
    wrong_aud = _sign_jwt(priv, {"sub": str(uuid4()), "aud": "wrong-aud"})
    bad_sig = _sign_jwt(other_priv, {"sub": str(uuid4()), "email": "bad@example.com"})
    no_sub = _sign_jwt(priv, {"email": "nosub@example.com"})
    bad_sub = _sign_jwt(priv, {"sub": "not-a-uuid", "email": "badsub@example.com"})

    with patch("app.api.deps._get_jwk_client", return_value=_FakeJWKClient(pub)):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for tok in (anon_token, wrong_iss, wrong_aud, bad_sig, no_sub, bad_sub):
                res = await client.get(
                    "/api/v1/me",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                assert res.status_code == 401, f"Expected 401 for token, got {res.status_code}: {res.text}"

        # Socket.IO auth must also reject anonymous JWTs
        assert await authenticate_socket(anon_token) is None


@pytest.mark.asyncio
async def test_dev_tokens_rejected_when_production_or_demo_disabled(
    monkeypatch: pytest.MonkeyPatch,
):
    """DEV_TOKENS must never work outside APP_ENV=development and DEMO_MODE=true."""
    _configure_supabase_env(monkeypatch, app_env="production", demo_mode="true")
    _priv, pub = _make_es256_keypair()
    with patch("app.api.deps._get_jwk_client", return_value=_FakeJWKClient(pub)):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get(
                "/api/v1/me",
                headers={"Authorization": "Bearer mock-admin-token"},
            )
            assert res.status_code == 401
        assert await authenticate_socket("mock-admin-token") is None


@pytest.mark.asyncio
async def test_missing_jwks_url_returns_503(monkeypatch: pytest.MonkeyPatch):
    """When SUPABASE_JWKS_URL is unset, real tokens fail closed with 503."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("SUPABASE_JWKS_URL", "")
    get_settings.cache_clear()

    transport = ASGITransport(app=socket_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(
            "/api/v1/me",
            headers={"Authorization": "Bearer some.jwt.token"},
        )
        assert res.status_code == 503
        assert res.json()["detail"] == "auth_not_configured"


@pytest.mark.asyncio
async def test_phone_otp_fails_closed_in_production_and_when_provider_unimplemented(
    monkeypatch: pytest.MonkeyPatch,
):
    """Mock OTP 123456 must not work in production or bypass a configured provider."""
    _configure_supabase_env(monkeypatch, app_env="production", demo_mode="false")
    priv, pub = _make_es256_keypair()
    token = _sign_jwt(
        priv,
        {"sub": str(uuid4()), "email": "prod.user@example.com", "email_confirmed_at": datetime.now(UTC).isoformat()},
    )

    with patch("app.api.deps._get_jwk_client", return_value=_FakeJWKClient(pub)):
        transport = ASGITransport(app=socket_app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Production with no provider -> 503
            res_start = await client.post(
                "/api/v1/me/phone/start",
                headers={"Authorization": f"Bearer {token}"},
                json={"phone_e164": "+919833334444"},
            )
            assert res_start.status_code == 503
            res_verify = await client.post(
                "/api/v1/me/phone/verify",
                headers={"Authorization": f"Bearer {token}"},
                json={"phone_e164": "+919833334444", "otp": "123456"},
            )
            assert res_verify.status_code == 503

            # Unimplemented provider configured -> 501 (never bypass)
            monkeypatch.setenv("PHONE_OTP_PROVIDER", "twilio")
            get_settings.cache_clear()
            res_provider = await client.post(
                "/api/v1/me/phone/verify",
                headers={"Authorization": f"Bearer {token}"},
                json={"phone_e164": "+919833334444", "otp": "999999"},
            )
            assert res_provider.status_code == 501


@pytest.mark.asyncio
async def test_officer_me_does_not_require_citizen_phone_verification():
    """Officers and admins should not be flagged as needing citizen phone verification."""
    transport = ASGITransport(app=socket_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for tok in ("mock-officer-token", "mock-senior-token", "mock-admin-token"):
            res = await client.get(
                "/api/v1/me",
                headers={"Authorization": f"Bearer {tok}"},
            )
            assert res.status_code == 200
            assert res.json()["data"]["needs_phone_verification"] is False


@pytest.mark.asyncio
async def test_ensure_profile_from_google_persists_email_verified(isolated_test_environment):
    """ensure_profile_from_google sets email_verified_at when email_verified=True."""
    factory = isolated_test_environment
    uid = uuid4()
    async with factory() as session:
        profile = await ensure_profile_from_google(
            session,
            supabase_user_id=uid,
            email="verified@example.com",
            display_name="Verified User",
            email_verified=True,
        )
        assert profile.role == "citizen"
        assert profile.email_verified_at is not None
