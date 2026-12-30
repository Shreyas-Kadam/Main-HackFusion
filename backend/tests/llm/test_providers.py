"""Unit tests for hardened Groq, OpenRouter, and Mock provider adapters."""

from __future__ import annotations

import json
import sys
import types

import httpx
import pytest

from app.llm.errors import (
    LLMAuthenticationError,
    LLMInvalidRequestError,
    LLMMalformedResponseError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMTransientError,
)
from app.llm.providers.base import GroqProvider, OpenRouterProvider
from app.llm.providers.mock import MockProvider


@pytest.mark.asyncio
async def test_mock_provider_multilingual_determinism() -> None:
    provider = MockProvider(model="mock-test")

    hi_res = await provider.chat(messages=[{"role": "user", "content": "मेरे घर के पास पानी की पाइप लीक है"}])
    mr_res = await provider.chat(messages=[{"role": "user", "content": "रस्त्यावर मोठा खड्डा आहे"}])

    hi_json = json.loads(hi_res["content"])
    mr_json = json.loads(mr_res["content"])

    assert hi_json["category_id"] == "water_supply"
    assert mr_json["category_id"] == "road_repair"
    assert hi_res["provider"] == "mock"
    assert hi_res["usage"] is None


@pytest.mark.asyncio
async def test_groq_provider_success_and_missing_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeCompletions:
        def __init__(self, response: object) -> None:
            self._response = response

        def create(self, **_kwargs: object) -> object:
            return self._response

    class _FakeGroq:
        def __init__(self, api_key: str, timeout: float = 30.0) -> None:
            self.api_key = api_key
            self.timeout = timeout
            self.chat = types.SimpleNamespace(
                completions=_FakeCompletions(
                    types.SimpleNamespace(
                        choices=[
                            types.SimpleNamespace(
                                message=types.SimpleNamespace(content='{"category_id": "electricity"}')
                            )
                        ],
                        usage=types.SimpleNamespace(prompt_tokens=15, completion_tokens=5, total_tokens=20),
                        model="groq-real-model",
                    )
                )
            )

    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(Groq=_FakeGroq))
    provider = GroqProvider(api_key="gsk_secret", model="default-groq")
    result = await provider.chat(messages=[{"role": "user", "content": "Power cut"}])

    assert result["content"] == '{"category_id": "electricity"}'
    assert result["model"] == "groq-real-model"
    assert result["provider"] == "groq"
    assert result["usage"] == {"prompt_tokens": 15, "completion_tokens": 5, "total_tokens": 20}


@pytest.mark.asyncio
async def test_groq_provider_malformed_and_error_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    class _AuthErr(Exception):
        status_code = 401

    class _RateErr(Exception):
        status_code = 429

    def _make_groq(exc_or_resp: object):
        class _FakeGroq:
            def __init__(self, **_kwargs: object) -> None:
                def _create(**_kw: object):
                    if isinstance(exc_or_resp, Exception):
                        raise exc_or_resp
                    return exc_or_resp

                self.chat = types.SimpleNamespace(
                    completions=types.SimpleNamespace(create=_create)
                )

        return _FakeGroq

    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(Groq=_make_groq(_AuthErr("bad gsk_123"))))
    with pytest.raises(LLMAuthenticationError) as auth_exc:
        await GroqProvider(api_key="gsk_123", model="m").chat(messages=[{"role": "user", "content": "x"}])
    assert "gsk_123" not in str(auth_exc.value)

    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(Groq=_make_groq(_RateErr("slow down"))))
    with pytest.raises(LLMRateLimitError):
        await GroqProvider(api_key="gsk_123", model="m").chat(messages=[{"role": "user", "content": "x"}])

    malformed = types.SimpleNamespace(choices=[], usage=None)
    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(Groq=_make_groq(malformed)))
    with pytest.raises(LLMMalformedResponseError):
        await GroqProvider(api_key="gsk_123", model="m").chat(messages=[{"role": "user", "content": "x"}])


@pytest.mark.asyncio
async def test_openrouter_provider_success_and_error_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    def _mock_async_client(handler):
        class _FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, *args, **kwargs):
                return handler(*args, **kwargs)

        return _FakeClient

    req = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")

    # Success
    ok_resp = httpx.Response(
        200,
        request=req,
        json={
            "model": "or-actual",
            "choices": [{"message": {"content": '{"ok": true}'}}],
            "usage": {"total_tokens": 42},
        },
    )
    monkeypatch.setattr(httpx, "AsyncClient", _mock_async_client(lambda *_a, **_kw: ok_resp))
    res = await OpenRouterProvider(api_key="or_key", model="or-default").chat(
        messages=[{"role": "user", "content": "hello"}]
    )
    assert res["model"] == "or-actual"
    assert res["provider"] == "openrouter"
    assert res["usage"] == {"total_tokens": 42}

    # Timeout
    def _raise_timeout(*_a, **_kw):
        raise httpx.ReadTimeout("timed out", request=req)

    monkeypatch.setattr(httpx, "AsyncClient", _mock_async_client(_raise_timeout))
    with pytest.raises(LLMTimeoutError):
        await OpenRouterProvider(api_key="or_key", model="or-default").chat(
            messages=[{"role": "user", "content": "hello"}]
        )

    # ConnectError -> transient
    def _raise_connect(*_a, **_kw):
        raise httpx.ConnectError("dns failed", request=req)

    monkeypatch.setattr(httpx, "AsyncClient", _mock_async_client(_raise_connect))
    with pytest.raises(LLMTransientError):
        await OpenRouterProvider(api_key="or_key", model="or-default").chat(
            messages=[{"role": "user", "content": "hello"}]
        )

    # 400 -> invalid request
    bad_resp = httpx.Response(400, request=req, json={"error": "bad"})
    monkeypatch.setattr(httpx, "AsyncClient", _mock_async_client(lambda *_a, **_kw: bad_resp))
    with pytest.raises(LLMInvalidRequestError):
        await OpenRouterProvider(api_key="or_key", model="or-default").chat(
            messages=[{"role": "user", "content": "hello"}]
        )

    # Malformed payload
    malformed_resp = httpx.Response(200, request=req, json={"choices": [{"message": {}}]})
    monkeypatch.setattr(httpx, "AsyncClient", _mock_async_client(lambda *_a, **_kw: malformed_resp))
    with pytest.raises(LLMMalformedResponseError):
        await OpenRouterProvider(api_key="or_key", model="or-default").chat(
            messages=[{"role": "user", "content": "hello"}]
        )
