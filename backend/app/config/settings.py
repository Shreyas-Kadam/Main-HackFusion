"""Backend application settings loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration matching backend/.env.example."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    api_prefix: str = "/api/v1"
    frontend_origin: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"

    supabase_url: str = ""
    supabase_jwks_url: str = ""
    supabase_service_role_key: str = ""
    database_url: str = ""

    groq_api_key: str = ""
    groq_chat_model: str = "openai/gpt-oss-120b"
    groq_stt_model: str = "whisper-large-v3-turbo"

    gemini_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-2"
    embedding_dimension: int = Field(default=768, ge=1)
    gemini_vision_model: str = ""

    openrouter_api_key: str = ""
    openrouter_model: str = ""

    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = ""

    phone_otp_provider: str = ""
    phone_otp_api_key: str = ""

    socket_cors_origins: str = "http://localhost:3000"
    demo_mode: bool = True
    demo_clock: bool = True
    llm_mode: str = "mock"
    llm_daily_request_limit: int = 90
    llm_max_output_tokens: int = 800


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
