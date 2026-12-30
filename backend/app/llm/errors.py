"""Consistent, non-sensitive error model for the LLM gateway and providers."""

from __future__ import annotations


class LLMError(Exception):
    """Base exception for all LLM gateway and provider errors."""

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


class LLMBudgetExceeded(LLMError):
    """Raised when the daily request or token budget is exhausted."""


class LLMProviderError(LLMError):
    """Base exception for provider-level failures."""


class LLMProviderUnavailable(LLMProviderError):
    """Raised when the configured LLM provider is disabled or unavailable."""


class LLMAuthenticationError(LLMProviderError):
    """Raised when provider credentials are invalid or rejected."""


class LLMInvalidRequestError(LLMProviderError):
    """Raised when a provider rejects a request as malformed or invalid."""


class LLMRateLimitError(LLMProviderError):
    """Raised when a provider rate-limits requests (eligible for one retry)."""


class LLMTimeoutError(LLMProviderError):
    """Raised when a provider request times out (eligible for one retry)."""


class LLMTransientError(LLMProviderError):
    """Explicit transient provider error eligible for a single retry."""


class LLMPermanentError(LLMProviderError):
    """Explicit permanent provider error that must not be retried."""


class LLMMalformedResponseError(LLMProviderError):
    """Raised when a provider returns an unexpected or malformed payload."""


class AudioValidationError(LLMError):
    """Raised when uploaded audio fails format, size, or integrity validation."""
