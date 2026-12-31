"""Regression tests for CORS origin parsing and /me/phone/start authentication."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import _parse_cors_origins
from app.main import app as socket_app


def test_parse_cors_origins_splits_trims_and_deduplicates():
    origins = _parse_cors_origins(
        "https://app.example.com/",
        " http://localhost:3000 , https://app.example.com , , https://staging.example.com/ ",
    )
    assert origins == [
        "https://app.example.com",
        "http://localhost:3000",
        "https://staging.example.com",
    ]


@pytest.mark.asyncio
async def test_phone_start_requires_authentication():
    transport = ASGITransport(app=socket_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/me/phone/start",
            json={"phone_e164": "+919876543210"},
        )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_phone_start_allows_authenticated_citizen():
    transport = ASGITransport(app=socket_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/me/phone/start",
            headers={"Authorization": "Bearer mock-dev-token"},
            json={"phone_e164": "+919876543210"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["phone_e164"] == "+919876543210"
    assert body["status"] == "otp_sent"
