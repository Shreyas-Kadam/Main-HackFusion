"""End-to-end verification of all 12 citizen intake & voice flows + schema compatibility."""

from __future__ import annotations

import io
import json
import wave

import pytest

from app.agents.llm_based import intake as intake_module
from app.agents.llm_based.intake import (
    clear_intake_session_cache,
    intake_extraction,
    process_voice_intake,
)
from app.config.settings import Settings
from app.llm.errors import AudioValidationError, LLMTransientError
from app.llm.speech_to_text import validate_audio_input
from app.schemas.grievance import GrievanceCreate


def _wav_bytes(frames: int = 800, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_all_multilingual_text_and_clarification_flows() -> None:
    clear_intake_session_cache()

    # 1. Marathi
    mr = await intake_extraction(text="माझ्या वस्तीत रस्त्यावर मोठा खड्डा आहे.", language="mr")
    assert mr["language"] == "mr"
    assert mr["category_id"] == "road_repair"

    # 2. Hindi
    hi = await intake_extraction(text="मेरे मोहल्ले में पानी की पाइप टूटी है।", language="hi")
    assert hi["language"] == "hi"
    assert hi["category_id"] == "water_supply"

    # 3. English
    en = await intake_extraction(
        text="Large pothole near Main Market, Haveli taluka.",
        language="en",
    )
    assert en["language"] == "en"
    assert en["category_id"] == "road_repair"

    # 4. Mixed-language
    mixed = await intake_extraction(text="Ward 4 मध्ये रस्त्यावर pothole आहे", language="mr")
    assert mixed["language_metadata"]["is_mixed"] is True

    # 5. Transliterated Marathi/Hindi
    translit = await intake_extraction(text="Mere mohalla me paani nahi aa raha hai", language="hi")
    assert translit["language_metadata"]["is_transliterated"] is True

    # 6 & 7. Missing essential info -> multi-turn clarification -> GrievanceCreate compatible
    t1 = await intake_extraction(
        text="Broken streetlight",
        language="en",
        session_id="e2e-s1",
        citizen_id="cit-1",
        turn_id="t1",
    )
    assert "location" in t1["missing_essential_fields"]
    assert t1["ready_for_submission"] is False

    # Session isolation: another citizen cannot access e2e-s1
    with pytest.raises(ValueError, match="not_your_intake_session"):
        await intake_extraction(
            text="Trying to hijack",
            language="en",
            session_id="e2e-s1",
            citizen_id="cit-2",
        )

    t2 = await intake_extraction(
        text="Near Station Road, taluka Pune",
        language="en",
        session_id="e2e-s1",
        citizen_id="cit-1",
        turn_id="t2",
    )
    assert t2["category_id"] == "electricity"
    assert t2["ready_for_submission"] is True

    # Verify compatibility with canonical GrievanceCreate schema
    payload = GrievanceCreate(
        idempotency_key="idem-e2e-1",
        category_id=t2["category_id"],
        original_text=t2["original_text"],
        original_language=t2["language"],
        taluka=t2["location"].get("taluka"),
        locality=t2["location"].get("locality"),
    )
    assert payload.category_id == "electricity"


@pytest.mark.asyncio
async def test_voice_followed_by_text_clarification_and_wav_duration_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_intake_session_cache()

    # Derived WAV duration works even when caller omits duration_seconds
    wav_meta = validate_audio_input(_wav_bytes(frames=1600, rate=8000), filename="short.wav")
    assert wav_meta["duration_seconds"] == pytest.approx(0.2)

    with pytest.raises(AudioValidationError, match="maximum of 1.0 seconds"):
        validate_audio_input(
            _wav_bytes(frames=16000, rate=8000),
            filename="too_long.wav",
            max_duration_seconds=1.0,
        )

    # 8 & 11. Valid audio -> voice intake -> follow-up text clarification
    voice_turn = await process_voice_intake(
        _wav_bytes(),
        filename="complaint.wav",
        language_hint="en",
        session_id="e2e-voice-1",
        citizen_id="cit-1",
        turn_id="vt1",
        settings=Settings(llm_mode="mock"),
    )
    assert voice_turn["input_source"] == "voice"
    assert voice_turn["category_id"] == "road_repair"

    text_followup = await intake_extraction(
        text="Near Main Market, taluka Haveli",
        language="en",
        session_id="e2e-voice-1",
        citizen_id="cit-1",
        turn_id="vt2",
    )
    assert text_followup["category_id"] == "road_repair"
    assert text_followup["location"]["taluka"] == "taluka Haveli"

    # 12. Provider failure and fallback behaviour in intake
    async def _failing_chat(**_kwargs: object) -> dict:
        raise LLMTransientError("provider down")

    monkeypatch.setattr(intake_module, "chat_completion", _failing_chat)
    fb = await intake_extraction(text="Garbage pile near market", language="en")
    assert fb["is_fallback"] is True
    assert fb["category_id"] == "garbage_collection"
    assert fb["fallback_reason"] == "LLMTransientError"
    assert json.loads(json.dumps(fb))["provider"] == "intake-fallback"
