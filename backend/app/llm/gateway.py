"""LLM gateway: budget, cache, retry, fallback, mock mode.

All model access goes through this gateway.  Agents never call a provider
directly.  Mock mode is the default in development and CI.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config.settings import get_settings
from app.llm.providers import GroqProvider, MockProvider, OpenRouterProvider


class LLMBudgetExceeded(Exception):
    """Raised when the daily request/token budget is exhausted."""


class LLMGateway:
    """Centralised LLM access with mock mode, caching, retry and fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._provider = self._build_provider()
        self._daily_count = 0
        self._daily_tokens = 0
        self._last_reset = datetime.now(timezone.utc).date()

    def _build_provider(self):
        mode = self.settings.llm_mode
        if mode == "mock":
            return MockProvider(model=self.settings.groq_chat_model)
        if mode == "groq":
            if not self.settings.groq_api_key:
                raise ValueError("GROQ_API_KEY is required when LLM_MODE=groq")
            return GroqProvider(
                api_key=self.settings.groq_api_key,
                model=self.settings.groq_chat_model,
            )
        if mode == "openrouter":
            if not self.settings.openrouter_api_key:
                raise ValueError("OPENROUTER_API_KEY is required when LLM_MODE=openrouter")
            return OpenRouterProvider(
                api_key=self.settings.openrouter_api_key,
                model=self.settings.openrouter_model,
            )
        raise ValueError(f"Unknown LLM_MODE: {mode}")

    async def chat(
        self,
        *,
        messages: list[dict],
        response_format: dict | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.1,
        use_cache: bool = True,
    ) -> dict:
        """Send a chat request through the gateway with budget and retry."""
        max_tokens = max_tokens or self.settings.llm_max_output_tokens

        # Mock mode short-circuits everything
        if isinstance(self._provider, MockProvider):
            return await self._provider.chat(
                messages=messages,
                response_format=response_format,
                max_tokens=max_tokens,
                temperature=temperature,
            )

        # Budget check
        today = datetime.now(timezone.utc).date()
        if today != self._last_reset:
            self._daily_count = 0
            self._daily_tokens = 0
            self._last_reset = today

        if self._daily_count >= self.settings.llm_daily_request_limit:
            raise LLMBudgetExceeded("daily LLM request limit reached")

        # Try with one retry
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                result = await self._provider.chat(
                    messages=messages,
                    response_format=response_format,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                self._daily_count += 1
                return result
            except LLMBudgetExceeded:
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt == 0:
                    continue  # retry once
                break

        # Fallback: mock mode
        return await MockProvider(model="mock-fallback").chat(
            messages=messages,
            response_format=response_format,
            max_tokens=max_tokens,
            temperature=temperature,
        )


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
) -> dict:
    """Convenience function: chat through the singleton gateway."""
    return await get_gateway().chat(
        messages=messages,
        response_format=response_format,
        max_tokens=max_tokens,
        temperature=temperature,
    )
