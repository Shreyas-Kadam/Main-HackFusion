"""Speech-to-text adapter (Groq Whisper Large V3 Turbo).

Mock mode returns a deterministic transcript so voice intake can be tested
without calling Groq's audio API. Provider failures raise ``TranscriptionError``
instead of silently returning an empty "successful" transcript.
"""

from __future__ import annotations

import io

from app.config.settings import get_settings


class TranscriptionError(RuntimeError):
    """Raised when audio transcription fails or cannot be completed."""


async def transcribe_audio(audio_bytes: bytes, filename: str | None = None) -> dict:
    """Transcribe audio bytes and return ``{transcript, detected_language, provider}``."""
    if not audio_bytes:
        raise TranscriptionError("empty_audio_file")

    settings = get_settings()

    if settings.llm_mode == "mock" or not settings.groq_api_key:
        return {
            "transcript": (
                "My road has a large pothole near the main market. "
                "It has been there for three days and is causing traffic problems."
            ),
            "detected_language": "en",
            "provider": "mock",
        }

    try:
        from groq import Groq

        client = Groq(api_key=settings.groq_api_key, timeout=30.0)
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename or "audio.webm"
        transcription = client.audio.transcriptions.create(
            file=audio_file,
            model=settings.groq_stt_model,
        )
        text = getattr(transcription, "text", "") or ""
        if not text.strip():
            raise TranscriptionError("empty_transcript_returned")
        detected = getattr(transcription, "language", None) or "en"
        return {
            "transcript": text,
            "detected_language": detected,
            "provider": "groq",
        }
    except TranscriptionError:
        raise
    except (ImportError, OSError, RuntimeError, ValueError, TypeError, AttributeError) as exc:
        raise TranscriptionError(f"transcription_failed: {exc}") from exc
