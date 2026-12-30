"""Speech-to-text adapter and audio validation pipeline (Groq Whisper Large V3 Turbo).

Mock mode returns a deterministic transcript so voice intake can be tested
without calling Groq's audio API.  Real mode validates audio constraints,
enforces timeouts, normalizes provider errors, and never fabricates text
when a real transcription fails.
"""

from __future__ import annotations

import asyncio
import io
import logging
import time
import wave
from pathlib import Path
from typing import Any

from app.config.settings import Settings, get_settings
from app.llm.config import LLMConfig
from app.llm.errors import (
    AudioValidationError,
    LLMAuthenticationError,
    LLMInvalidRequestError,
    LLMMalformedResponseError,
    LLMProviderError,
    LLMProviderUnavailable,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMTransientError,
)
from app.llm.language import (
    identify_language,
    normalize_complaint_text,
    normalize_language_code,
)
from app.observability.langfuse_client import get_langfuse

logger = logging.getLogger(__name__)

SUPPORTED_AUDIO_EXTENSIONS = frozenset(
    {".webm", ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".mp4", ".mpeg", ".mpga"}
)
SUPPORTED_AUDIO_MIME_TYPES = frozenset(
    {
        "audio/webm",
        "video/webm",
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/mp4",
        "audio/m4a",
        "audio/x-m4a",
        "audio/ogg",
        "audio/flac",
        "application/octet-stream",
    }
)
DEFAULT_MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB Whisper limit
DEFAULT_MAX_AUDIO_DURATION_SECONDS = 300.0

_MOCK_TRANSCRIPTS: dict[str, str] = {
    "en": (
        "My road has a large pothole near the main market. "
        "It has been there for three days and is causing traffic problems."
    ),
    "hi": "मुख्य बाजार के पास सड़क पर बड़ा गड्ढा है और तीन दिन से पानी भरा है।",
    "mr": "मुख्य बाजाराजवळ रस्त्यावर मोठा खड्डा आहे आणि तीन दिवसांपासून पाणी साचले आहे.",
}


def _check_magic_bytes(audio_bytes: bytes, ext: str) -> None:
    """Reject obviously corrupted or non-audio payloads for known container formats."""
    if len(audio_bytes) < 4:
        raise AudioValidationError("Audio payload is too short to be valid")

    if ext == ".wav" and not (audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE"):
        raise AudioValidationError("Corrupted or invalid WAV audio header")
    if ext == ".ogg" and not audio_bytes.startswith(b"OggS"):
        raise AudioValidationError("Corrupted or invalid OGG audio header")
    if ext == ".flac" and not audio_bytes.startswith(b"fLaC"):
        raise AudioValidationError("Corrupted or invalid FLAC audio header")
    if ext == ".webm" and not audio_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        raise AudioValidationError("Corrupted or invalid WebM audio header")
    if ext in {".mp4", ".m4a"} and len(audio_bytes) >= 8 and audio_bytes[4:8] != b"ftyp":
        raise AudioValidationError("Corrupted or invalid MP4/M4A audio header")
    if ext in {".mp3", ".mpga"}:
        is_id3 = audio_bytes.startswith(b"ID3")
        is_frame_sync = audio_bytes[0] == 0xFF and (audio_bytes[1] & 0xE0) == 0xE0
        if not (is_id3 or is_frame_sync):
            raise AudioValidationError("Corrupted or invalid MP3 audio header")


def validate_audio_input(
    audio_bytes: bytes,
    *,
    filename: str | None = None,
    content_type: str | None = None,
    duration_seconds: float | None = None,
    max_bytes: int = DEFAULT_MAX_AUDIO_BYTES,
    max_duration_seconds: float = DEFAULT_MAX_AUDIO_DURATION_SECONDS,
) -> dict[str, Any]:
    """Validate audio bytes, format, MIME type, size, and optional duration."""
    if not isinstance(audio_bytes, (bytes, bytearray)) or len(audio_bytes) == 0:
        raise AudioValidationError("Audio payload is empty")

    raw = bytes(audio_bytes)
    if len(raw) > max_bytes:
        raise AudioValidationError(
            f"Audio payload exceeds maximum size of {max_bytes} bytes"
        )

    if duration_seconds is not None:
        if duration_seconds <= 0:
            raise AudioValidationError("Audio duration must be positive")
        if duration_seconds > max_duration_seconds:
            raise AudioValidationError(
                f"Audio duration exceeds maximum of {max_duration_seconds} seconds"
            )

    resolved_name = filename or "audio.webm"
    ext = Path(resolved_name).suffix.lower()
    if ext not in SUPPORTED_AUDIO_EXTENSIONS:
        raise AudioValidationError(f"Unsupported audio format: {ext or 'unknown'}")

    if content_type is not None:
        normalized_mime = content_type.split(";")[0].strip().lower()
        if normalized_mime and normalized_mime not in SUPPORTED_AUDIO_MIME_TYPES:
            raise AudioValidationError(f"Unsupported audio MIME type: {normalized_mime}")

    _check_magic_bytes(raw, ext)

    derived_duration = duration_seconds
    if ext == ".wav" and derived_duration is None:
        try:
            with wave.open(io.BytesIO(raw), "rb") as wav_reader:
                frames = wav_reader.getnframes()
                rate = wav_reader.getframerate()
                if rate <= 0 or frames <= 0:
                    raise AudioValidationError("WAV audio has no playable frames")
                derived_duration = frames / float(rate)
        except wave.Error as exc:
            raise AudioValidationError("Corrupted or invalid WAV audio stream") from exc

        if derived_duration > max_duration_seconds:
            raise AudioValidationError(
                f"Audio duration exceeds maximum of {max_duration_seconds} seconds"
            )

    return {
        "filename": resolved_name,
        "extension": ext,
        "byte_size": len(raw),
        "content_type": content_type,
        "duration_seconds": derived_duration,
    }


def _normalize_stt_exception(exc: Exception) -> LLMProviderError:
    """Normalize Groq Whisper exceptions without exposing secrets or payloads."""
    if isinstance(exc, LLMProviderError):
        return exc
    cls_name = type(exc).__name__
    status_code = getattr(exc, "status_code", None)
    if isinstance(exc, TimeoutError) or "Timeout" in cls_name:
        return LLMTimeoutError("groq stt request timed out", provider="groq")
    if "Connection" in cls_name or isinstance(exc, (ConnectionError, OSError)):
        return LLMTransientError("groq stt connection error", provider="groq")
    if status_code in {401, 403} or "Authentication" in cls_name or "Permission" in cls_name:
        return LLMAuthenticationError("groq stt authentication failed", provider="groq")
    if status_code == 429 or "RateLimit" in cls_name:
        return LLMRateLimitError("groq stt rate limit exceeded", provider="groq")
    if status_code in {400, 404, 422} or "BadRequest" in cls_name:
        return LLMInvalidRequestError("groq stt rejected audio request", provider="groq")
    if isinstance(status_code, int) and status_code >= 500:
        return LLMTransientError("groq stt temporary server error", provider="groq")
    return LLMProviderError(f"groq stt failure ({cls_name})", provider="groq")


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str | None = None,
    *,
    content_type: str | None = None,
    language_hint: str | None = None,
    duration_seconds: float | None = None,
    timeout_seconds: float | None = None,
    fallback_on_error: bool = True,
    settings: Settings | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Validate and transcribe audio bytes, returning transcript and provenance metadata."""
    started_at = time.monotonic()
    resolved_settings = settings or get_settings()
    config = LLMConfig.from_settings(resolved_settings)
    effective_timeout = timeout_seconds or config.request_timeout_seconds

    audio_meta = validate_audio_input(
        audio_bytes,
        filename=filename,
        content_type=content_type,
        duration_seconds=duration_seconds,
    )

    if config.mode == "disabled":
        raise LLMProviderUnavailable("STT provider is disabled", provider="disabled")

    hint = normalize_language_code(language_hint)
    if config.mode == "mock":
        mock_lang = hint if hint in _MOCK_TRANSCRIPTS else "en"
        raw_transcript = _MOCK_TRANSCRIPTS[mock_lang]
        normalized = normalize_complaint_text(raw_transcript)
        lang_info = identify_language(normalized, declared_language=mock_lang)
        _record_stt_observability(
            trace_id=trace_id,
            provider="mock",
            model="mock-whisper",
            started_at=started_at,
            status="success",
            fallback_used=False,
        )
        return {
            "transcript": normalized,
            "raw_transcript": raw_transcript,
            "detected_language": lang_info["detected_language"],
            "language_metadata": lang_info,
            "provider": "mock",
            "model": "mock-whisper",
            "is_mock": True,
            "is_fallback": False,
            "audio_metadata": audio_meta,
        }

    if not resolved_settings.groq_api_key:
        raise LLMProviderUnavailable(
            "GROQ_API_KEY is required for real speech-to-text transcription",
            provider="groq",
        )

    audio_file: io.BytesIO | None = None
    try:
        import groq

        audio_file = io.BytesIO(bytes(audio_bytes))
        audio_file.name = audio_meta["filename"]

        kwargs: dict[str, Any] = {
            "file": audio_file,
            "model": resolved_settings.groq_stt_model,
            "response_format": "verbose_json",
        }
        if hint in {"en", "hi", "mr"}:
            kwargs["language"] = hint

        async_client_cls = getattr(groq, "AsyncGroq", None)
        if async_client_cls is not None:
            client = async_client_cls(
                api_key=resolved_settings.groq_api_key,
                timeout=effective_timeout,
            )
            transcription = await asyncio.wait_for(
                client.audio.transcriptions.create(**kwargs),
                timeout=effective_timeout,
            )
        else:
            client = groq.Groq(
                api_key=resolved_settings.groq_api_key,
                timeout=effective_timeout,
            )
            transcription = await asyncio.wait_for(
                asyncio.to_thread(client.audio.transcriptions.create, **kwargs),
                timeout=effective_timeout,
            )

        if isinstance(transcription, dict):
            raw_text = transcription.get("text")
            provider_lang = transcription.get("language")
            provider_duration = transcription.get("duration")
        else:
            raw_text = getattr(transcription, "text", None)
            provider_lang = getattr(transcription, "language", None)
            provider_duration = getattr(transcription, "duration", None)

        if not isinstance(raw_text, str) or not raw_text.strip():
            raise LLMMalformedResponseError(
                "groq stt returned empty or non-string transcript",
                provider="groq",
            )

        normalized = normalize_complaint_text(raw_text)
        normalized_provider_lang = normalize_language_code(
            provider_lang if isinstance(provider_lang, str) else None
        )
        lang_info = identify_language(
            normalized,
            declared_language=(
                normalized_provider_lang
                if normalized_provider_lang != "unknown"
                else hint
            ),
        )
        if normalized_provider_lang in {"en", "hi", "mr"}:
            lang_info["detected_language"] = normalized_provider_lang

        if isinstance(provider_duration, (int, float)):
            audio_meta["provider_duration_seconds"] = float(provider_duration)

        logger.info(
            "STT transcription succeeded provider=groq model=%s bytes=%d lang=%s",
            resolved_settings.groq_stt_model,
            audio_meta["byte_size"],
            lang_info["detected_language"],
        )
        _record_stt_observability(
            trace_id=trace_id,
            provider="groq",
            model=resolved_settings.groq_stt_model,
            started_at=started_at,
            status="success",
            fallback_used=False,
        )
        return {
            "transcript": normalized,
            "raw_transcript": raw_text,
            "detected_language": lang_info["detected_language"],
            "language_metadata": lang_info,
            "provider": "groq",
            "model": resolved_settings.groq_stt_model,
            "is_mock": False,
            "is_fallback": False,
            "audio_metadata": audio_meta,
        }
    except Exception as exc:
        normalized_exc = _normalize_stt_exception(exc)
        error_type = type(normalized_exc).__name__
        logger.warning(
            "STT transcription failed provider=groq model=%s bytes=%d error_type=%s",
            resolved_settings.groq_stt_model,
            audio_meta["byte_size"],
            error_type,
        )
        _record_stt_observability(
            trace_id=trace_id,
            provider="groq",
            model=resolved_settings.groq_stt_model,
            started_at=started_at,
            status="fallback" if fallback_on_error else "error",
            fallback_used=fallback_on_error,
            error_type=error_type,
        )
        if not fallback_on_error:
            raise normalized_exc from exc
        return {
            "transcript": "",
            "raw_transcript": "",
            "detected_language": hint if hint != "unknown" else "en",
            "language_metadata": identify_language("", declared_language=hint),
            "provider": "mock-fallback",
            "model": "mock-fallback",
            "is_mock": True,
            "is_fallback": True,
            "fallback_reason": error_type,
            "audio_metadata": audio_meta,
        }
    finally:
        if audio_file is not None:
            audio_file.close()


def _record_stt_observability(
    *,
    trace_id: str | None,
    provider: str,
    model: str,
    started_at: float,
    status: str,
    fallback_used: bool,
    error_type: str | None = None,
) -> None:
    duration_ms = int((time.monotonic() - started_at) * 1000)
    try:
        get_langfuse().record_llm_call(
            trace_id=trace_id,
            provider=provider,
            model=model,
            duration_ms=duration_ms,
            retry_count=0,
            cache_hit=False,
            fallback_used=fallback_used,
            status=status,
            error_type=error_type,
        )
    except Exception:  # noqa: BLE001
        logger.debug("STT observability recording skipped due to internal error")
