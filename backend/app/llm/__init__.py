"""LLM package exports."""

from app.llm.config import LLMConfig
from app.llm.embeddings import EmbeddingModel, get_embedding_model
from app.llm.errors import (
    AudioValidationError,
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
from app.llm.language import (
    SUPPORTED_LANGUAGES,
    identify_language,
    normalize_complaint_text,
    normalize_language_code,
)
from app.llm.safety import (
    PromptSafetyHook,
    build_safe_messages,
    redact_sensitive_text,
    validate_structured_json,
    wrap_untrusted_text,
)
from app.llm.speech_to_text import transcribe_audio, validate_audio_input

__all__ = [
    "SUPPORTED_LANGUAGES",
    "AudioValidationError",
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
    "identify_language",
    "normalize_complaint_text",
    "normalize_language_code",
    "redact_sensitive_text",
    "transcribe_audio",
    "validate_audio_input",
    "validate_structured_json",
    "wrap_untrusted_text",
]
