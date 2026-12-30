"""LLM gateway: budget, cache, retry, fallback, mock mode, and observability.

All model access goes through this gateway.  Agents never call a provider
directly.  Mock mode is the default in development and CI.

Process-local limitation:
    Request/token budget counters and the LRU response cache are stored
    in-memory per process.  Multi-worker deployments should persist counters
    to the `llm_usage` table in a later stage.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any

from app.config.settings import Settings, get_settings
from app.llm.config import LLMConfig
from app.llm.errors import (
    LLMAuthenticationError,
    LLMBudgetExceeded,
    LLMInvalidRequestError,
    LLMMalformedResponseError,
    LLMPermanentError,
    LLMProviderUnavailable,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMTransientError,
)
from app.llm.providers import (
    GroqProvider,
    LLMProvider,
    MockProvider,
    OpenRouterProvider,
)
from app.observability.langfuse_client import get_langfuse

logger = logging.getLogger(__name__)

_TRANSIENT_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
_TRANSIENT_CLASS_NAMES = frozenset(
    {
        "APIConnectionError",
        "APITimeoutError",
        "ConnectError",
        "NetworkError",
        "RateLimitError",
        "InternalServerError",
        "TimeoutException",
    }
)


def _extract_status_code(exc: Exception) -> int | None:
    """Extract an HTTP status code from a provider or HTTPX exception, if present."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    response = getattr(exc, "response", None)
    if response is not None:
        resp_status = getattr(response, "status_code", None)
        if isinstance(resp_status, int):
            return resp_status
    return None


def _is_transient_error(exc: Exception) -> bool:
    """Return True only for transient errors safe to retry once."""
    if isinstance(
        exc,
        (
            LLMBudgetExceeded,
            LLMProviderUnavailable,
            LLMAuthenticationError,
            LLMInvalidRequestError,
            LLMMalformedResponseError,
            LLMPermanentError,
            ValueError,
            TypeError,
            KeyError,
        ),
    ):
        return False

    if isinstance(
        exc,
        (
            LLMTransientError,
            LLMTimeoutError,
            LLMRateLimitError,
            TimeoutError,
            ConnectionError,
            OSError,
        ),
    ):
        return True

    status_code = _extract_status_code(exc)
    if status_code is not None:
        return status_code in _TRANSIENT_STATUS_CODES

    for cls in type(exc).__mro__:
        if cls.__name__ in _TRANSIENT_CLASS_NAMES:
            return True

    return False


def _extract_total_tokens(usage: Any) -> int | None:
    """Extract total token count from provider usage without inventing missing numbers."""
    if not isinstance(usage, dict):
        return None
    total = usage.get("total_tokens")
    if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
        return total
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    parts = [
        val
        for val in (prompt, completion)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0
    ]
    if parts:
        return sum(parts)
    return None


def _build_cache_key(
    *,
    provider: str,
    model: str,
    messages: list[dict],
    system_prompt: str | None,
    prompt_version: str | None,
    response_format: dict | None,
    max_tokens: int,
    temperature: float,
) -> str:
    """Build a deterministic SHA-256 cache key distinguishing all request dimensions."""
    payload = {
        "provider": provider,
        "model": model,
        "messages": messages,
        "system_prompt": system_prompt,
        "prompt_version": prompt_version,
        "response_format": response_format,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _copy_response(response: dict, *, cached: bool) -> dict:
    """Return a shallow-safe copy of a response dict with explicit cache metadata."""
    copied = dict(response)
    if isinstance(copied.get("usage"), dict):
        copied["usage"] = dict(copied["usage"])
    copied["cached"] = cached
    return copied


class LLMGateway:
    """Centralised LLM access with mock mode, caching, retry, fallback, and observability."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        config: LLMConfig | None = None,
        provider: LLMProvider | None = None,
        mode: str | None = None,
        daily_token_limit: int | None = None,
        max_cache_size: int | None = None,
        cache_enabled: bool | None = None,
        request_timeout_seconds: float | None = None,
        max_retries: int | None = None,
        fallback_enabled: bool | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.config = config or LLMConfig.from_settings(
            self.settings,
            mode=mode,
            daily_token_limit=daily_token_limit,
            cache_max_size=max_cache_size,
            cache_enabled=cache_enabled,
            request_timeout_seconds=request_timeout_seconds,
            max_retries=max_retries,
            fallback_enabled=fallback_enabled,
        )
        self._mode = self.config.mode
        self._provider_name = self._mode
        self._provider = provider if provider is not None else self._build_provider()
        if provider is not None:
            self._provider_name = getattr(provider, "provider_name", self._mode)

        self._lock = threading.RLock()
        self._daily_count = 0
        self._daily_tokens = 0
        self._failed_requests = 0
        self._last_reset = datetime.now(UTC).date()
        self._usage_by_model: dict[str, dict[str, int]] = {}
        self._daily_token_limit = self.config.daily_token_limit

        self._max_cache_size = self.config.cache_max_size
        self._cache: OrderedDict[str, dict] = OrderedDict()
        self._cache_hits = 0
        self._cache_misses = 0

    def _build_provider(self) -> LLMProvider | None:
        mode = self._mode
        if mode == "mock":
            return MockProvider(model=self.config.groq_model)
        if mode == "groq":
            if not self.settings.groq_api_key:
                raise ValueError("GROQ_API_KEY is required when LLM_MODE=groq")
            return GroqProvider(
                api_key=self.settings.groq_api_key,
                model=self.config.groq_model,
                timeout_seconds=self.config.request_timeout_seconds,
            )
        if mode == "openrouter":
            if not self.settings.openrouter_api_key:
                raise ValueError("OPENROUTER_API_KEY is required when LLM_MODE=openrouter")
            return OpenRouterProvider(
                api_key=self.settings.openrouter_api_key,
                model=self.config.openrouter_model,
                timeout_seconds=self.config.request_timeout_seconds,
            )
        if mode == "disabled":
            return None
        raise ValueError(f"Unknown LLM_MODE: {mode}")

    def _reset_daily_counters_if_needed(self) -> None:
        today = datetime.now(UTC).date()
        if today != self._last_reset:
            self._daily_count = 0
            self._daily_tokens = 0
            self._failed_requests = 0
            self._usage_by_model.clear()
            self._last_reset = today

    def _check_budget_or_raise(self) -> None:
        with self._lock:
            self._reset_daily_counters_if_needed()
            if self._daily_count >= self.config.daily_request_limit:
                raise LLMBudgetExceeded("daily LLM request limit reached")
            if (
                self._daily_token_limit is not None
                and self._daily_tokens >= self._daily_token_limit
            ):
                raise LLMBudgetExceeded("daily LLM token limit reached")

    def _record_usage(self, model_name: str, total_tokens: int | None) -> None:
        with self._lock:
            self._reset_daily_counters_if_needed()
            self._daily_count += 1
            bucket = self._usage_by_model.setdefault(
                model_name,
                {"requests": 0, "tokens": 0, "missing_usage_requests": 0},
            )
            bucket["requests"] += 1
            if total_tokens is not None:
                self._daily_tokens += total_tokens
                bucket["tokens"] += total_tokens
            else:
                bucket["missing_usage_requests"] += 1

    def _record_failure(self) -> None:
        with self._lock:
            self._reset_daily_counters_if_needed()
            self._failed_requests += 1

    def _get_cached(self, cache_key: str) -> dict | None:
        with self._lock:
            entry = self._cache.get(cache_key)
            if entry is None:
                self._cache_misses += 1
                logger.debug("LLM cache miss key=%s", cache_key[:12])
                return None
            self._cache.move_to_end(cache_key)
            self._cache_hits += 1
            logger.debug("LLM cache hit key=%s", cache_key[:12])
            return _copy_response(entry, cached=True)

    def _set_cached(self, cache_key: str, response: dict) -> None:
        if self._max_cache_size <= 0 or not self.config.cache_enabled:
            return
        with self._lock:
            self._cache[cache_key] = _copy_response(response, cached=False)
            self._cache.move_to_end(cache_key)
            while len(self._cache) > self._max_cache_size:
                self._cache.popitem(last=False)

    def _record_observability(
        self,
        *,
        trace_id: str | None,
        provider: str,
        model: str,
        started_at: float,
        retry_count: int,
        cache_hit: bool,
        fallback_used: bool,
        status: str,
        usage: dict[str, int] | None = None,
        error_type: str | None = None,
    ) -> None:
        duration_ms = int((time.monotonic() - started_at) * 1000)
        try:
            get_langfuse().record_llm_call(
                trace_id=trace_id,
                provider=provider,
                model=model,
                duration_ms=duration_ms,
                retry_count=retry_count,
                cache_hit=cache_hit,
                fallback_used=fallback_used,
                status=status,
                usage=usage,
                error_type=error_type,
            )
        except Exception:  # noqa: BLE001
            logger.debug("Observability recording skipped due to internal error")

    def get_stats(self) -> dict[str, Any]:
        """Return observable gateway counters without sensitive payloads."""
        with self._lock:
            self._reset_daily_counters_if_needed()
            return {
                "mode": self._mode,
                "provider": self._provider_name,
                "daily_requests": self._daily_count,
                "daily_request_limit": self.config.daily_request_limit,
                "daily_tokens": self._daily_tokens,
                "daily_token_limit": self._daily_token_limit,
                "failed_requests": self._failed_requests,
                "cache_enabled": self.config.cache_enabled,
                "cache_hits": self._cache_hits,
                "cache_misses": self._cache_misses,
                "cache_size": len(self._cache),
                "usage_by_model": {k: dict(v) for k, v in self._usage_by_model.items()},
            }

    async def chat(
        self,
        *,
        messages: list[dict],
        response_format: dict | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.1,
        use_cache: bool = True,
        system_prompt: str | None = None,
        prompt_version: str | None = None,
        idempotent: bool = True,
        fallback_on_error: bool | None = None,
        timeout_seconds: float | None = None,
        trace_id: str | None = None,
    ) -> dict:
        """Send a chat request through the gateway with cache, budget, retry, and fallback."""
        started_at = time.monotonic()
        if self._provider is None:
            self._record_observability(
                trace_id=trace_id,
                provider=self._provider_name,
                model="none",
                started_at=started_at,
                retry_count=0,
                cache_hit=False,
                fallback_used=False,
                status="error",
                error_type="LLMProviderUnavailable",
            )
            raise LLMProviderUnavailable("LLM provider is disabled or unavailable", provider="disabled")

        max_tokens = max_tokens or self.config.max_output_tokens
        effective_timeout = timeout_seconds or self.config.request_timeout_seconds
        effective_fallback = (
            self.config.fallback_enabled if fallback_on_error is None else fallback_on_error
        )
        cache_allowed = use_cache and self.config.cache_enabled

        effective_messages = (
            [{"role": "system", "content": system_prompt}, *messages]
            if system_prompt is not None
            else messages
        )
        model_name = getattr(self._provider, "model", self._provider_name)
        cache_key = _build_cache_key(
            provider=self._provider_name,
            model=model_name,
            messages=effective_messages,
            system_prompt=system_prompt,
            prompt_version=prompt_version,
            response_format=response_format,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        # Mock mode short-circuits real-provider budget while remaining deterministic and cacheable
        if isinstance(self._provider, MockProvider):
            if cache_allowed:
                cached = self._get_cached(cache_key)
                if cached is not None:
                    self._record_observability(
                        trace_id=trace_id,
                        provider="mock",
                        model=cached.get("model", model_name),
                        started_at=started_at,
                        retry_count=0,
                        cache_hit=True,
                        fallback_used=False,
                        status="success",
                    )
                    return cached

            result = await self._provider.chat(
                messages=effective_messages,
                response_format=response_format,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            enriched = {
                **result,
                "provider": "mock",
                "model": result.get("model", model_name),
                "is_mock": True,
                "is_fallback": False,
                "cached": False,
                "attempts": 1,
            }
            if cache_allowed:
                self._set_cached(cache_key, enriched)
            self._record_observability(
                trace_id=trace_id,
                provider="mock",
                model=enriched["model"],
                started_at=started_at,
                retry_count=0,
                cache_hit=False,
                fallback_used=False,
                status="success",
            )
            return enriched

        # Budget check before real provider call
        self._check_budget_or_raise()

        if cache_allowed:
            cached = self._get_cached(cache_key)
            if cached is not None:
                self._record_observability(
                    trace_id=trace_id,
                    provider=cached.get("provider", self._provider_name),
                    model=cached.get("model", model_name),
                    started_at=started_at,
                    retry_count=0,
                    cache_hit=True,
                    fallback_used=False,
                    status="success",
                    usage=cached.get("usage"),
                )
                return cached

        max_attempts = (1 + self.config.max_retries) if idempotent else 1
        last_error: Exception | None = None
        attempts_made = 0

        for attempt in range(max_attempts):
            attempts_made = attempt + 1
            try:
                result = await asyncio.wait_for(
                    self._provider.chat(
                        messages=effective_messages,
                        response_format=response_format,
                        max_tokens=max_tokens,
                        temperature=temperature,
                    ),
                    timeout=effective_timeout,
                )
                total_tokens = _extract_total_tokens(result.get("usage"))
                response_model = result.get("model", model_name)
                self._record_usage(response_model, total_tokens)

                enriched = {
                    **result,
                    "provider": result.get("provider", self._provider_name),
                    "model": response_model,
                    "is_mock": False,
                    "is_fallback": False,
                    "cached": False,
                    "attempts": attempts_made,
                    "usage_reported": total_tokens is not None,
                }
                if cache_allowed:
                    self._set_cached(cache_key, enriched)
                logger.info(
                    "LLM request succeeded provider=%s model=%s attempts=%d tokens=%s",
                    self._provider_name,
                    response_model,
                    attempts_made,
                    total_tokens if total_tokens is not None else "unknown",
                )
                self._record_observability(
                    trace_id=trace_id,
                    provider=enriched["provider"],
                    model=response_model,
                    started_at=started_at,
                    retry_count=attempts_made - 1,
                    cache_hit=False,
                    fallback_used=False,
                    status="success",
                    usage=enriched.get("usage"),
                )
                return enriched
            except (LLMBudgetExceeded, LLMProviderUnavailable) as exc:
                self._record_failure()
                self._record_observability(
                    trace_id=trace_id,
                    provider=self._provider_name,
                    model=model_name,
                    started_at=started_at,
                    retry_count=attempts_made - 1,
                    cache_hit=False,
                    fallback_used=False,
                    status="error",
                    error_type=type(exc).__name__,
                )
                raise
            except TimeoutError:
                timeout_err = LLMTimeoutError(
                    f"{self._provider_name} request timed out",
                    provider=self._provider_name,
                )
                last_error = timeout_err
                logger.warning(
                    "LLM provider timeout provider=%s model=%s attempt=%d",
                    self._provider_name,
                    model_name,
                    attempts_made,
                )
                if attempt == 0 and attempt + 1 < max_attempts and idempotent:
                    continue
                break
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                status_code = _extract_status_code(exc)
                transient = _is_transient_error(exc)
                logger.warning(
                    "LLM provider error provider=%s model=%s attempt=%d transient=%s error_type=%s status=%s",
                    self._provider_name,
                    model_name,
                    attempts_made,
                    transient,
                    type(exc).__name__,
                    status_code,
                )
                if attempt == 0 and attempt + 1 < max_attempts and idempotent and transient:
                    continue
                break

        self._record_failure()
        error_type = type(last_error).__name__ if last_error is not None else "UnknownError"

        if not effective_fallback and last_error is not None:
            self._record_observability(
                trace_id=trace_id,
                provider=self._provider_name,
                model=model_name,
                started_at=started_at,
                retry_count=max(0, attempts_made - 1),
                cache_hit=False,
                fallback_used=False,
                status="error",
                error_type=error_type,
            )
            raise last_error

        logger.warning(
            "LLM falling back to mock-fallback provider=%s model=%s attempts=%d error_type=%s",
            self._provider_name,
            model_name,
            attempts_made,
            error_type,
        )
        fallback_result = await MockProvider(model="mock-fallback").chat(
            messages=effective_messages,
            response_format=response_format,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        self._record_observability(
            trace_id=trace_id,
            provider="mock-fallback",
            model="mock-fallback",
            started_at=started_at,
            retry_count=max(0, attempts_made - 1),
            cache_hit=False,
            fallback_used=True,
            status="fallback",
            error_type=error_type,
        )
        return {
            **fallback_result,
            "provider": "mock-fallback",
            "model": "mock-fallback",
            "is_mock": True,
            "is_fallback": True,
            "cached": False,
            "attempts": attempts_made,
            "fallback_reason": error_type,
        }


# Module-level singleton
_gateway: LLMGateway | None = None


def get_gateway() -> LLMGateway:
    """Return the singleton LLM gateway."""
    global _gateway
    if _gateway is None:
        _gateway = LLMGateway()
    return _gateway


async def chat_completion(
    *,
    messages: list[dict],
    response_format: dict | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.1,
    use_cache: bool = True,
    system_prompt: str | None = None,
    prompt_version: str | None = None,
    idempotent: bool = True,
    fallback_on_error: bool | None = None,
    timeout_seconds: float | None = None,
    trace_id: str | None = None,
) -> dict:
    """Convenience function: chat through the singleton gateway."""
    return await get_gateway().chat(
        messages=messages,
        response_format=response_format,
        max_tokens=max_tokens,
        temperature=temperature,
        use_cache=use_cache,
        system_prompt=system_prompt,
        prompt_version=prompt_version,
        idempotent=idempotent,
        fallback_on_error=fallback_on_error,
        timeout_seconds=timeout_seconds,
        trace_id=trace_id,
    )
