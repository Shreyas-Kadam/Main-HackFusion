"""Speech-to-text adapter (Groq Whisper Large V3 Turbo).

Mock mode returns a deterministic transcript so voice intake can be tested
without calling Groq's audio API.
"""

from __future__ import annotations

from app.config.settings import get_settings


async def transcribe_audio(audio_bytes: bytes, filename: str | None = None) -> dict:
    """Transcribe audio bytes and return {transcript, detected_language}.

    In mock mode, returns a fixed sample transcript.  Real mode calls
    Groq's Whisper Large V3 Turbo API.
    """
    settings = get_settings()

    if settings.llm_mode == "mock" or not settings.groq_api_key:
        return {
            "transcript": "My road has a large pothole near the main market. It has been there for three days and is causing traffic problems.",
            "detected_language": "en",
            "provider": "mock",
        }

    try:
        from groq import Groq

        client = Groq(api_key=settings.groq_api_key)
        # Groq speech-to-text expects a file-like object
        import io

        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename or "audio.webm"
        transcription = client.audio.transcriptions.create(
            file=audio_file,
            model=settings.groq_stt_model,
        )
        return {
            "transcript": transcription.text,
            "detected_language": "en",  # Whisper returns language in some responses
            "provider": "groq",
        }
    except (ImportError, OSError, RuntimeError, ValueError, TypeError, AttributeError):
        # Fallback to mock
        return {
            "transcript": "",
            "detected_language": "en",
            "provider": "mock-fallback",
        }
