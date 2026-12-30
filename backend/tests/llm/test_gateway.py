"""Focused unit tests for the Stage 1 LLM gateway."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.config.settings import Settings
from app.llm.gateway import (
    LLMBudgetExceeded,
    LLMGateway,
    LLMPermanentError,
    LLMProviderUnavailable,
    LLMTransientError,
)
from app.llm.providers.base import GroqProvider, LLMProvider, OpenRouterProvider


class StubProvider(LLMProvider):
    """Test double for a real LLM provider."""

    def __init__(
        self,
        *,
        provider_name: str = "groq",
        model: str = "stub-model",
        responses: list[dict | Exception] | None = None,
    ) -> None:
        self.provider_name = provider_name
        self.model = model
        self._responses = list(responses or [])
        self.calls: list[dict] = []

    async def chat(
        self,
        *,
        messages: list[dict],
        response_format: dict | None = None,
        max_tokens: int = 800,
        temperature: float = 0.1,
    ) -> dict:
        self.calls.append(
            {
                "messages": messages,
                "response_format": response_format,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        )
        if not self._responses:
            return {
                "content": json.dumps({"ok": True}),
                "model": self.model,
                "provider": self.provider_name,
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "llm_mode": "mock",
        "llm_daily_request_limit": 5,
        "llm_max_output_tokens": 400,
        "groq_api_key": "",
        "groq_chat_model": "openai/gpt-oss-120b",
        "openrouter_api_key": "",
        "openrouter_model": "meta-llama/llama-3.3-70b-instruct:free",
    }
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.mark.asyncio
async def test_mock_mode_is_deterministic_valid_json_and_explicit() -> None:
    gateway = LLMGateway(settings=_make_settings(llm_mode="mock"))
    messages = [{"role": "user", "content": "Huge pothole on Main Street"}]

    first = await gateway.chat(messages=messages, use_cache=False)
    second = await gateway.chat(messages=messages, use_cache=False)

    assert first["provider"] == "mock"
    assert first["is_mock"] is True
    assert first["is_fallback"] is False
    assert first["cached"] is False
    assert first["content"] == second["content"]

    parsed = json.loads(first["content"])
    assert parsed["category_id"] == "road_repair"
    assert gateway.get_stats()["daily_requests"] == 0


def test_real_provider_selection_and_validation() -> None:
    groq_gw = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="gsk_test_key"),
    )
    assert isinstance(groq_gw._provider, GroqProvider)

    or_gw = LLMGateway(
        settings=_make_settings(llm_mode="openrouter", openrouter_api_key="or_test_key"),
    )
    assert isinstance(or_gw._provider, OpenRouterProvider)

    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        LLMGateway(settings=_make_settings(llm_mode="groq", groq_api_key=""))

    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        LLMGateway(settings=_make_settings(llm_mode="openrouter", openrouter_api_key=""))

    with pytest.raises(ValueError, match="Unknown LLM_MODE"):
        LLMGateway(settings=_make_settings(llm_mode="invalid-mode"))


@pytest.mark.asyncio
async def test_provider_disabled_raises_unavailable() -> None:
    gateway = LLMGateway(settings=_make_settings(llm_mode="disabled"))
    with pytest.raises(LLMProviderUnavailable):
        await gateway.chat(messages=[{"role": "user", "content": "Water leak"}])


@pytest.mark.asyncio
async def test_cache_hit_and_miss_and_budget_preservation() -> None:
    provider = StubProvider(
        responses=[
            {
                "content": json.dumps({"category_id": "water_supply"}),
                "model": "stub-model",
                "provider": "groq",
                "usage": {"total_tokens": 25},
            }
        ]
    )
    gateway = LLMGateway(settings=_make_settings(llm_mode="groq", groq_api_key="k"), provider=provider)
    messages = [{"role": "user", "content": "Broken water pipe near ward 4"}]

    first = await gateway.chat(messages=messages)
    second = await gateway.chat(messages=messages)

    assert first["cached"] is False
    assert first["is_mock"] is False
    assert first["is_fallback"] is False
    assert second["cached"] is True
    assert second["content"] == first["content"]
    assert len(provider.calls) == 1

    stats = gateway.get_stats()
    assert stats["cache_misses"] == 1
    assert stats["cache_hits"] == 1
    assert stats["daily_requests"] == 1
    assert stats["daily_tokens"] == 25


@pytest.mark.asyncio
async def test_cache_key_separation_across_dimensions() -> None:
    provider = StubProvider(
        responses=[
            {"content": "r1", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}},
            {"content": "r2", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}},
            {"content": "r3", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}},
            {"content": "r4", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}},
            {"content": "r5", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}},
            {"content": "r6", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}},
        ]
    )
    gateway = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k", llm_daily_request_limit=20),
        provider=provider,
    )
    base_messages = [{"role": "user", "content": "Streetlight is out"}]

    await gateway.chat(messages=base_messages, system_prompt="sys-v1", prompt_version="v1", temperature=0.1, max_tokens=100)
    await gateway.chat(messages=base_messages, system_prompt="sys-v2", prompt_version="v1", temperature=0.1, max_tokens=100)
    await gateway.chat(messages=base_messages, system_prompt="sys-v1", prompt_version="v2", temperature=0.1, max_tokens=100)
    await gateway.chat(messages=base_messages, system_prompt="sys-v1", prompt_version="v1", temperature=0.5, max_tokens=100)
    await gateway.chat(messages=base_messages, system_prompt="sys-v1", prompt_version="v1", temperature=0.1, max_tokens=200)
    await gateway.chat(
        messages=base_messages,
        system_prompt="sys-v1",
        prompt_version="v1",
        temperature=0.1,
        max_tokens=100,
        response_format={"type": "json_object"},
    )

    assert len(provider.calls) == 6
    assert gateway.get_stats()["cache_misses"] == 6
    assert gateway.get_stats()["cache_hits"] == 0


@pytest.mark.asyncio
async def test_token_accounting_and_missing_usage_does_not_invent_counts() -> None:
    provider = StubProvider(
        responses=[
            {"content": "a", "model": "m1", "provider": "groq", "usage": None},
            {
                "content": "b",
                "model": "m1",
                "provider": "groq",
                "usage": {"prompt_tokens": 12, "completion_tokens": 8},
            },
        ]
    )
    gateway = LLMGateway(settings=_make_settings(llm_mode="groq", groq_api_key="k"), provider=provider)

    res1 = await gateway.chat(messages=[{"role": "user", "content": "msg 1"}])
    res2 = await gateway.chat(messages=[{"role": "user", "content": "msg 2"}])

    assert res1["usage_reported"] is False
    assert res2["usage_reported"] is True
    stats = gateway.get_stats()
    assert stats["daily_requests"] == 2
    assert stats["daily_tokens"] == 20
    assert stats["usage_by_model"]["m1"]["missing_usage_requests"] == 1


@pytest.mark.asyncio
async def test_request_and_token_budget_enforcement_and_daily_reset() -> None:
    provider = StubProvider(
        responses=[
            {"content": "1", "model": "m1", "provider": "groq", "usage": {"total_tokens": 30}},
            {"content": "2", "model": "m1", "provider": "groq", "usage": {"total_tokens": 30}},
        ]
    )
    gateway = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k", llm_daily_request_limit=2),
        provider=provider,
    )

    await gateway.chat(messages=[{"role": "user", "content": "req 1"}])
    await gateway.chat(messages=[{"role": "user", "content": "req 2"}])

    with pytest.raises(LLMBudgetExceeded, match="request limit"):
        await gateway.chat(messages=[{"role": "user", "content": "req 3"}])

    # Token limit enforcement
    token_provider = StubProvider(
        responses=[
            {"content": "1", "model": "m1", "provider": "groq", "usage": {"total_tokens": 50}},
        ]
    )
    token_gw = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k", llm_daily_request_limit=10),
        provider=token_provider,
        daily_token_limit=50,
    )
    await token_gw.chat(messages=[{"role": "user", "content": "token req 1"}])
    with pytest.raises(LLMBudgetExceeded, match="token limit"):
        await token_gw.chat(messages=[{"role": "user", "content": "token req 2"}])

    # Simulate UTC day rollover
    token_gw._last_reset = datetime.now(UTC).date() - timedelta(days=1)
    res = await token_gw.chat(messages=[{"role": "user", "content": "token req 3"}])
    assert res["content"] == "1" or res["is_mock"] is False


@pytest.mark.asyncio
async def test_one_retry_on_transient_error_and_idempotency_guard() -> None:
    provider = StubProvider(
        responses=[
            LLMTransientError("temporary timeout"),
            {"content": "recovered", "model": "m1", "provider": "groq", "usage": {"total_tokens": 11}},
        ]
    )
    gateway = LLMGateway(settings=_make_settings(llm_mode="groq", groq_api_key="k"), provider=provider)

    result = await gateway.chat(messages=[{"role": "user", "content": "transient test"}])
    assert result["content"] == "recovered"
    assert result["attempts"] == 2
    assert result["is_fallback"] is False
    assert len(provider.calls) == 2

    # Non-idempotent requests must not be retried even on transient error
    non_idem_provider = StubProvider(responses=[TimeoutError("timed out")])
    non_idem_gw = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k"),
        provider=non_idem_provider,
    )
    fallback = await non_idem_gw.chat(
        messages=[{"role": "user", "content": "non-idempotent"}],
        idempotent=False,
    )
    assert len(non_idem_provider.calls) == 1
    assert fallback["attempts"] == 1
    assert fallback["is_fallback"] is True


@pytest.mark.asyncio
async def test_no_retry_on_permanent_error_and_explicit_fallback() -> None:
    req = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    bad_resp = httpx.Response(401, request=req)
    http_401 = httpx.HTTPStatusError("unauthorized", request=req, response=bad_resp)

    provider = StubProvider(responses=[http_401, LLMPermanentError("bad payload")])
    gateway = LLMGateway(settings=_make_settings(llm_mode="groq", groq_api_key="k"), provider=provider)

    fallback = await gateway.chat(messages=[{"role": "user", "content": "Garbage pile on road"}])
    assert len(provider.calls) == 1
    assert fallback["provider"] == "mock-fallback"
    assert fallback["model"] == "mock-fallback"
    assert fallback["is_mock"] is True
    assert fallback["is_fallback"] is True
    assert fallback["cached"] is False
    assert fallback["fallback_reason"] == "HTTPStatusError"
    assert gateway.get_stats()["daily_requests"] == 0
    assert gateway.get_stats()["cache_size"] == 0

    # fallback_on_error=False must surface the error explicitly
    with pytest.raises(LLMPermanentError):
        await gateway.chat(
            messages=[{"role": "user", "content": "another"}],
            fallback_on_error=False,
        )


@pytest.mark.asyncio
async def test_sensitive_data_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    secret_key = "gsk_super_secret_api_key_999"
    complaint_text = "My name is Asha Sharma, phone 9876543210, domestic harassment at Flat 12"
    provider = StubProvider(
        responses=[
            RuntimeError(f"Auth failed for {secret_key} with payload {complaint_text}"),
        ]
    )
    gateway = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key=secret_key),
        provider=provider,
    )

    with caplog.at_level(logging.DEBUG, logger="app.llm.gateway"):
        result = await gateway.chat(messages=[{"role": "user", "content": complaint_text}])

    assert result["is_fallback"] is True
    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert secret_key not in combined_logs
    assert "Asha Sharma" not in combined_logs
    assert "9876543210" not in combined_logs
    assert "Flat 12" not in combined_logs
    assert "RuntimeError" in combined_logs


@pytest.mark.asyncio
async def test_cache_eviction_and_mutable_response_safety() -> None:
    provider = StubProvider(
        responses=[
            {"content": "c1", "model": "m1", "provider": "groq", "usage": {"total_tokens": 5}},
            {"content": "c2", "model": "m1", "provider": "groq", "usage": {"total_tokens": 5}},
            {"content": "c3", "model": "m1", "provider": "groq", "usage": {"total_tokens": 5}},
        ]
    )
    gateway = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k", llm_daily_request_limit=10),
        provider=provider,
        max_cache_size=2,
    )

    r1 = await gateway.chat(messages=[{"role": "user", "content": "q1"}])
    r1["usage"]["total_tokens"] = 9999  # Mutate caller copy
    r1_cached = await gateway.chat(messages=[{"role": "user", "content": "q1"}])
    assert r1_cached["cached"] is True
    assert r1_cached["usage"]["total_tokens"] == 5

    await gateway.chat(messages=[{"role": "user", "content": "q2"}])
    await gateway.chat(messages=[{"role": "user", "content": "q3"}])
    assert gateway.get_stats()["cache_size"] == 2


@pytest.mark.asyncio
async def test_concurrent_requests_and_timeout_handling() -> None:
    import asyncio

    provider = StubProvider(
        responses=[
            {"content": f"ok-{i}", "model": "m1", "provider": "groq", "usage": {"total_tokens": 10}}
            for i in range(5)
        ]
    )
    gateway = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k", llm_daily_request_limit=10),
        provider=provider,
    )
    results = await asyncio.gather(
        *[gateway.chat(messages=[{"role": "user", "content": f"concurrent-{i}"}]) for i in range(5)]
    )
    assert len(results) == 5
    assert gateway.get_stats()["daily_requests"] == 5
    assert gateway.get_stats()["daily_tokens"] == 50

    class _SlowProvider(LLMProvider):
        provider_name = "groq"
        model = "slow-model"

        async def chat(self, **_kwargs: object) -> dict:
            await asyncio.sleep(0.2)
            return {"content": "late", "model": self.model, "provider": "groq", "usage": None}

    slow_gw = LLMGateway(
        settings=_make_settings(llm_mode="groq", groq_api_key="k"),
        provider=_SlowProvider(),
        request_timeout_seconds=0.02,
        max_retries=0,
        fallback_enabled=True,
    )
    timed_out = await slow_gw.chat(messages=[{"role": "user", "content": "slow"}])
    assert timed_out["is_fallback"] is True
    assert timed_out["fallback_reason"] == "LLMTimeoutError"


def test_config_validation_rejects_invalid_values() -> None:
    from app.llm.config import LLMConfig

    with pytest.raises(ValueError):
        LLMConfig(mode="invalid")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        LLMConfig(request_timeout_seconds=0.0)
    with pytest.raises(ValueError):
        LLMConfig(max_retries=5)
