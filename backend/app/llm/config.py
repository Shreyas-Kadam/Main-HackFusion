"""Validated LLM configuration integrated with application Settings."""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config.settings import Settings, get_settings

LLMMode = Literal["mock", "groq", "openrouter", "disabled"]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    lowered = raw.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean value for {name}: {raw!r}")


def _env_int(name: str, default: int | None) -> int | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw.strip())


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw.strip())


class LLMConfig(BaseModel):
    """Runtime LLM gateway configuration with safe defaults and validation."""

    mode: LLMMode = "mock"
    default_model: str = "openai/gpt-oss-120b"
    groq_model: str = "openai/gpt-oss-120b"
    openrouter_model: str = ""
    request_timeout_seconds: float = Field(default=30.0, gt=0.0, le=300.0)
    max_retries: int = Field(default=1, ge=0, le=1)
    cache_enabled: bool = True
    cache_max_size: int = Field(default=256, ge=0, le=10000)
    daily_request_limit: int = Field(default=90, ge=0)
    daily_token_limit: int | None = Field(default=None, ge=0)
    max_output_tokens: int = Field(default=800, ge=1, le=32768)
    fallback_enabled: bool = True

    @field_validator("mode", mode="before")
    @classmethod
    def _normalize_mode(cls, value: object) -> str:
        if not isinstance(value, str):
            raise TypeError("LLM mode must be a string")
        normalized = value.strip().lower()
        if normalized == "none":
            return "disabled"
        if normalized not in {"mock", "groq", "openrouter", "disabled"}:
            raise ValueError(f"Unknown LLM_MODE: {value!r}")
        return normalized

    @classmethod
    def from_settings(
        cls,
        settings: Settings | None = None,
        *,
        mode: str | None = None,
        daily_token_limit: int | None = None,
        cache_max_size: int | None = None,
        cache_enabled: bool | None = None,
        request_timeout_seconds: float | None = None,
        max_retries: int | None = None,
        fallback_enabled: bool | None = None,
    ) -> LLMConfig:
        """Build validated LLMConfig from Settings (and env overrides when settings is None)."""
        use_env_fallbacks = settings is None
        resolved = settings or get_settings()

        raw_mode = mode if mode is not None else resolved.llm_mode
        resolved_token_limit = (
            daily_token_limit
            if daily_token_limit is not None
            else getattr(
                resolved,
                "llm_daily_token_limit",
                _env_int("LLM_DAILY_TOKEN_LIMIT", None) if use_env_fallbacks else None,
            )
        )
        resolved_timeout = (
            request_timeout_seconds
            if request_timeout_seconds is not None
            else getattr(
                resolved,
                "llm_request_timeout_seconds",
                _env_float("LLM_REQUEST_TIMEOUT_SECONDS", 30.0) if use_env_fallbacks else 30.0,
            )
        )
        resolved_retries = (
            max_retries
            if max_retries is not None
            else getattr(
                resolved,
                "llm_max_retries",
                _env_int("LLM_MAX_RETRIES", 1) if use_env_fallbacks else 1,
            )
        )
        resolved_cache_enabled = (
            cache_enabled
            if cache_enabled is not None
            else getattr(
                resolved,
                "llm_cache_enabled",
                _env_bool("LLM_CACHE_ENABLED", True) if use_env_fallbacks else True,
            )
        )
        resolved_cache_size = (
            cache_max_size
            if cache_max_size is not None
            else getattr(
                resolved,
                "llm_cache_max_size",
                _env_int("LLM_CACHE_MAX_SIZE", 256) if use_env_fallbacks else 256,
            )
        )
        resolved_fallback = (
            fallback_enabled
            if fallback_enabled is not None
            else getattr(
                resolved,
                "llm_fallback_enabled",
                _env_bool("LLM_FALLBACK_ENABLED", True) if use_env_fallbacks else True,
            )
        )

        return cls(
            mode=raw_mode,
            default_model=resolved.groq_chat_model,
            groq_model=resolved.groq_chat_model,
            openrouter_model=resolved.openrouter_model,
            request_timeout_seconds=resolved_timeout,
            max_retries=resolved_retries if resolved_retries is not None else 1,
            cache_enabled=resolved_cache_enabled,
            cache_max_size=resolved_cache_size if resolved_cache_size is not None else 256,
            daily_request_limit=resolved.llm_daily_request_limit,
            daily_token_limit=resolved_token_limit,
            max_output_tokens=resolved.llm_max_output_tokens,
            fallback_enabled=resolved_fallback,
        )
