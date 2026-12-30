"""Tests for audio validation, Whisper STT adapter, and end-to-end voice intake."""

from __future__ import annotations

import asyncio
import io
import logging
import sys
import types
import wave

import pytest

from app.agents.llm_based.intake import clear_intake_session_cache, process_voice_intake
from app.config.settings import Settings
from app.llm.errors import AudioValidationError, LLMProviderUnavailable, LLMTimeoutError
from app.llm.speech_to_text import transcribe_audio, validate_audio_input


def _make_wav_bytes(num_frames: int = 800, sample_rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_writer:
        wav_writer.setnchannels(1)
        wav_writer.setsampwidth(2)
        wav_writer.setframerate(sample_rate)
        wav_writer.writeframes(b"\x00\x00" * num_frames)
    return buf.getvalue()


_VALID_WAV_HEADER = _make_wav_bytes()
_VALID_WEBM_HEADER = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81webm"


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "llm_mode": "mock",
        "groq_api_key": "",
        "groq_stt_model": "whisper-large-v3-turbo",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_audio_validation_rejects_empty_corrupted_unsupported_and_oversized() -> None:
    with pytest.raises(AudioValidationError, match="empty"):
        validate_audio_input(b"", filename="clip.wav")

    with pytest.raises(AudioValidationError, match="Unsupported audio format"):
        validate_audio_input(b"12345678", filename="notes.txt")

    with pytest.raises(AudioValidationError, match="MIME type"):
        validate_audio_input(_VALID_WAV_HEADER, filename="clip.wav", content_type="text/plain")

    with pytest.raises(AudioValidationError, match="Corrupted or invalid WAV"):
        validate_audio_input(b"NOT_A_WAV_FILE_DATA", filename="clip.wav")

    with pytest.raises(AudioValidationError, match="maximum size"):
        validate_audio_input(_VALID_WAV_HEADER, filename="clip.wav", max_bytes=8)

    with pytest.raises(AudioValidationError, match="duration"):
        validate_audio_input(_VALID_WAV_HEADER, filename="clip.wav", duration_seconds=600.0)

    meta = validate_audio_input(_VALID_WAV_HEADER, filename="clip.wav", content_type="audio/wav")
    assert meta["extension"] == ".wav"
    assert meta["byte_size"] == len(_VALID_WAV_HEADER)


@pytest.mark.asyncio
async def test_transcribe_audio_mock_multilingual_and_disabled() -> None:
    mr = await transcribe_audio(
        _VALID_WEBM_HEADER,
        filename="voice.webm",
        language_hint="mr",
        settings=_settings(llm_mode="mock"),
    )
    assert mr["provider"] == "mock"
    assert mr["is_mock"] is True
    assert mr["is_fallback"] is False
    assert mr["detected_language"] == "mr"
    assert len(mr["transcript"]) > 0

    with pytest.raises(LLMProviderUnavailable):
        await transcribe_audio(
            _VALID_WEBM_HEADER,
            filename="voice.webm",
            settings=_settings(llm_mode="disabled"),
        )


@pytest.mark.asyncio
async def test_transcribe_audio_real_groq_timeout_and_no_fabricated_fallback(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    class _OkTranscriptions:
        async def create(self, **_kwargs: object) -> object:
            return types.SimpleNamespace(
                text="  मुख्य बाजार के पास पानी लीक है  ",
                language="hindi",
                duration=4.2,
            )

    class _OkAsyncGroq:
        def __init__(self, **_kwargs: object) -> None:
            self.audio = types.SimpleNamespace(transcriptions=_OkTranscriptions())

    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(AsyncGroq=_OkAsyncGroq))
    res = await transcribe_audio(
        _VALID_WAV_HEADER,
        filename="complaint.wav",
        settings=_settings(llm_mode="groq", groq_api_key="gsk_secret_stt"),
    )
    assert res["provider"] == "groq"
    assert res["is_mock"] is False
    assert res["is_fallback"] is False
    assert res["detected_language"] == "hi"
    assert res["transcript"] == "मुख्य बाजार के पास पानी लीक है"
    assert res["audio_metadata"]["provider_duration_seconds"] == 4.2

    # Timeout with fallback_on_error=True must NOT fabricate complaint text
    class _SlowTranscriptions:
        async def create(self, **_kwargs: object) -> object:
            await asyncio.sleep(0.2)
            return types.SimpleNamespace(text="never reached", language="en")

    class _SlowAsyncGroq:
        def __init__(self, **_kwargs: object) -> None:
            self.audio = types.SimpleNamespace(transcriptions=_SlowTranscriptions())

    monkeypatch.setitem(sys.modules, "groq", types.SimpleNamespace(AsyncGroq=_SlowAsyncGroq))
    with caplog.at_level(logging.WARNING, logger="app.llm.speech_to_text"):
        fallback = await transcribe_audio(
            _VALID_WAV_HEADER,
            filename="complaint.wav",
            timeout_seconds=0.02,
            fallback_on_error=True,
            settings=_settings(llm_mode="groq", groq_api_key="gsk_secret_stt"),
        )
    assert fallback["transcript"] == ""
    assert fallback["is_fallback"] is True
    assert fallback["fallback_reason"] == "LLMTimeoutError"
    assert "gsk_secret_stt" not in caplog.text

    with pytest.raises(LLMTimeoutError):
        await transcribe_audio(
            _VALID_WAV_HEADER,
            filename="complaint.wav",
            timeout_seconds=0.02,
            fallback_on_error=False,
            settings=_settings(llm_mode="groq", groq_api_key="gsk_secret_stt"),
        )


@pytest.mark.asyncio
async def test_process_voice_intake_end_to_end_and_failed_stt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_intake_session_cache()

    voice_out = await process_voice_intake(
        _VALID_WEBM_HEADER,
        filename="voice.webm",
        language_hint="en",
        session_id="voice-sess-1",
        settings=_settings(llm_mode="mock"),
    )
    assert voice_out["input_source"] == "voice"
    assert voice_out["category_id"] == "road_repair"
    assert voice_out["transcription"]["provider"] == "mock"
    assert voice_out["is_mock"] is True

    # Failed STT must return transcription_failed=True, never a fabricated draft
    async def _failed_stt(*_args: object, **_kwargs: object) -> dict:
        return {
            "transcript": "",
            "detected_language": "en",
            "language_metadata": {},
            "provider": "mock-fallback",
            "model": "mock-fallback",
            "is_mock": True,
            "is_fallback": True,
            "fallback_reason": "LLMTimeoutError",
            "audio_metadata": {"byte_size": 10},
        }

    import app.agents.llm_based.intake as intake_mod

    monkeypatch.setattr(intake_mod, "transcribe_audio", _failed_stt)
    failed_out = await process_voice_intake(
        _VALID_WEBM_HEADER,
        filename="voice.webm",
        settings=_settings(llm_mode="groq", groq_api_key="gsk_x"),
    )
    assert failed_out["transcription_failed"] is True
    assert failed_out["ready_for_submission"] is False
    assert failed_out["category_id"] is None
    assert failed_out["is_fallback"] is True
