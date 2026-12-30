"""LLM providers: base interface and hardened adapter implementations."""

from __future__ import annotations

import asyncio
import json
from abc import ABC, abstractmethod

from app.llm.errors import (
    LLMAuthenticationError,
    LLMInvalidRequestError,
    LLMMalformedResponseError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMTransientError,
)


def _extract_usage_dict(raw_usage: object) -> dict[str, int] | None:
    """Normalize provider usage metadata without inventing missing counts."""
    if raw_usage is None:
        return None
    if isinstance(raw_usage, dict):
        prompt = raw_usage.get("prompt_tokens")
        completion = raw_usage.get("completion_tokens")
        total = raw_usage.get("total_tokens")
    else:
        prompt = getattr(raw_usage, "prompt_tokens", None)
        completion = getattr(raw_usage, "completion_tokens", None)
        total = getattr(raw_usage, "total_tokens", None)

    usage: dict[str, int] = {}
    if isinstance(prompt, int) and not isinstance(prompt, bool) and prompt >= 0:
        usage["prompt_tokens"] = prompt
    if isinstance(completion, int) and not isinstance(completion, bool) and completion >= 0:
        usage["completion_tokens"] = completion
    if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
        usage["total_tokens"] = total
    return usage or None


def _normalize_http_status_error(
    *,
    provider: str,
    status_code: int | None,
) -> LLMProviderError:
    """Map an HTTP status code to a normalized non-sensitive provider exception."""
    if status_code in {401, 403}:
        return LLMAuthenticationError(
            f"{provider} authentication failed",
            provider=provider,
            status_code=status_code,
        )
    if status_code == 429:
        return LLMRateLimitError(
            f"{provider} rate limit exceeded",
            provider=provider,
            status_code=status_code,
        )
    if status_code in {400, 404, 422}:
        return LLMInvalidRequestError(
            f"{provider} rejected request",
            provider=provider,
            status_code=status_code,
        )
    if status_code in {408, 500, 502, 503, 504}:
        return LLMTransientError(
            f"{provider} temporary service error",
            provider=provider,
            status_code=status_code,
        )
    return LLMProviderError(
        f"{provider} request failed",
        provider=provider,
        status_code=status_code,
    )


class LLMProvider(ABC):
    """Abstract base for chat model providers."""

    provider_name: str = "base"

    @abstractmethod
    async def chat(
        self,
        *,
        messages: list[dict],
        response_format: dict | None = None,
        max_tokens: int = 800,
        temperature: float = 0.1,
    ) -> dict:
        """Send a chat completion request and return the parsed response."""
        raise NotImplementedError


class GroqProvider(LLMProvider):
    """Groq-hosted chat model provider."""

    provider_name: str = "groq"

    def __init__(self, api_key: str, model: str, timeout_seconds: float = 30.0):
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def chat(
        self,
        *,
        messages,
        response_format=None,
        max_tokens=800,
        temperature=0.1,
        timeout_seconds: float | None = None,
    ) -> dict:
        import groq

        effective_timeout = timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format

        async_client_cls = getattr(groq, "AsyncGroq", None)
        try:
            if async_client_cls is not None:
                client = async_client_cls(api_key=self.api_key, timeout=effective_timeout)
                response = await client.chat.completions.create(**kwargs)
            else:
                client = groq.Groq(api_key=self.api_key, timeout=effective_timeout)
                response = await asyncio.to_thread(client.chat.completions.create, **kwargs)
        except Exception as exc:
            cls_name = type(exc).__name__
            status_code = getattr(exc, "status_code", None)
            if isinstance(exc, TimeoutError) or "Timeout" in cls_name:
                raise LLMTimeoutError(
                    "groq request timed out",
                    provider=self.provider_name,
                    status_code=status_code if isinstance(status_code, int) else None,
                ) from exc
            if "Connection" in cls_name or isinstance(exc, (ConnectionError, OSError)):
                raise LLMTransientError(
                    "groq connection error",
                    provider=self.provider_name,
                ) from exc
            if isinstance(status_code, int):
                raise _normalize_http_status_error(
                    provider=self.provider_name,
                    status_code=status_code,
                ) from exc
            if "Authentication" in cls_name or "Permission" in cls_name:
                raise LLMAuthenticationError(
                    "groq authentication failed",
                    provider=self.provider_name,
                ) from exc
            if "RateLimit" in cls_name:
                raise LLMRateLimitError(
                    "groq rate limit exceeded",
                    provider=self.provider_name,
                ) from exc
            if "BadRequest" in cls_name or "NotFound" in cls_name or "Unprocessable" in cls_name:
                raise LLMInvalidRequestError(
                    "groq rejected request",
                    provider=self.provider_name,
                ) from exc
            raise LLMProviderError(
                f"groq provider failure ({cls_name})",
                provider=self.provider_name,
            ) from exc

        choices = getattr(response, "choices", None)
        if not choices or not isinstance(choices, list):
            raise LLMMalformedResponseError(
                "groq response missing choices",
                provider=self.provider_name,
            )
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None) if message is not None else None
        if not isinstance(content, str):
            raise LLMMalformedResponseError(
                "groq response missing string message content",
                provider=self.provider_name,
            )

        usage = _extract_usage_dict(getattr(response, "usage", None))
        model_used = getattr(response, "model", None)
        return {
            "content": content,
            "model": model_used if isinstance(model_used, str) and model_used else self.model,
            "provider": self.provider_name,
            "usage": usage,
        }


class OpenRouterProvider(LLMProvider):
    """Optional OpenRouter free-model fallback."""

    provider_name: str = "openrouter"

    def __init__(self, api_key: str, model: str, timeout_seconds: float = 30.0):
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def chat(
        self,
        *,
        messages,
        response_format=None,
        max_tokens=800,
        temperature=0.1,
        timeout_seconds: float | None = None,
    ) -> dict:
        import httpx

        effective_timeout = timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format is not None:
            payload["response_format"] = response_format

        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=effective_timeout,
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                "openrouter request timed out",
                provider=self.provider_name,
            ) from exc
        except (httpx.ConnectError, httpx.NetworkError) as exc:
            raise LLMTransientError(
                "openrouter connection error",
                provider=self.provider_name,
            ) from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            raise _normalize_http_status_error(
                provider=self.provider_name,
                status_code=status_code,
            ) from exc
        except (json.JSONDecodeError, ValueError) as exc:
            raise LLMMalformedResponseError(
                "openrouter returned invalid JSON",
                provider=self.provider_name,
            ) from exc

        if not isinstance(data, dict):
            raise LLMMalformedResponseError(
                "openrouter response must be a JSON object",
                provider=self.provider_name,
            )
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMMalformedResponseError(
                "openrouter response missing choices",
                provider=self.provider_name,
            )
        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise LLMMalformedResponseError(
                "openrouter response missing string message content",
                provider=self.provider_name,
            )

        model_used = data.get("model")
        return {
            "content": content,
            "model": model_used if isinstance(model_used, str) and model_used else self.model,
            "provider": self.provider_name,
            "usage": _extract_usage_dict(data.get("usage")),
        }
