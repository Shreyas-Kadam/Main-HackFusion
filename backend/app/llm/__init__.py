"""LLM package exports."""

from app.llm.config import LLMConfig
from app.llm.embeddings import EmbeddingModel, get_embedding_model
from app.llm.errors import (
    LLMAuthenticationError,
    LLMBudgetExceeded,
    LLMError,
    LLMInvalidRequestError,
    LLMMalformedResponseError,
    LLMPermanentError,
    LLMProviderError,
    LLMProviderUnavailable,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMTransientError,
)
from app.llm.gateway import LLMGateway, chat_completion, get_gateway
from app.llm.safety import (
    PromptSafetyHook,
    build_safe_messages,
    redact_sensitive_text,
    validate_structured_json,
    wrap_untrusted_text,
)

__all__ = [
    "EmbeddingModel",
    "LLMAuthenticationError",
    "LLMBudgetExceeded",
    "LLMConfig",
    "LLMError",
    "LLMGateway",
    "LLMInvalidRequestError",
    "LLMMalformedResponseError",
    "LLMPermanentError",
    "LLMProviderError",
    "LLMProviderUnavailable",
    "LLMRateLimitError",
    "LLMTimeoutError",
    "LLMTransientError",
    "PromptSafetyHook",
    "build_safe_messages",
    "chat_completion",
    "get_embedding_model",
    "get_gateway",
    "redact_sensitive_text",
    "validate_structured_json",
    "wrap_untrusted_text",
]
