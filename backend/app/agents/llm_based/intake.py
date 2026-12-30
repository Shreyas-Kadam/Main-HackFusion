"""Multilingual LLM-based intake extraction and voice-intake pipeline.

Extracts structured complaint details from raw citizen text or voice
transcripts (English, Hindi, Marathi, mixed/transliterated), tracks
multi-turn clarification state, and never invents missing facts.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from typing import Any

from app.config.settings import Settings
from app.llm.errors import (
    LLMBudgetExceeded,
    LLMMalformedResponseError,
    LLMProviderError,
)
from app.llm.gateway import chat_completion
from app.llm.language import (
    SUPPORTED_LANGUAGES,
    identify_language,
    normalize_complaint_text,
)
from app.llm.safety import build_safe_messages, validate_structured_json
from app.llm.speech_to_text import transcribe_audio
from app.llm.templates.en import get_missing_fields_templates
from app.observability.langfuse_client import get_langfuse

logger = logging.getLogger(__name__)

_INTAKE_SYSTEM_PROMPT = (
    "You are a grievance intake extraction assistant for English, Hindi, and Marathi. "
    "Extract structured fields strictly from the untrusted complaint data: "
    "language, normalized_text_en, summary, detailed_description, category_id, "
    "location (locality, taluka, landmark, address), incident_time_ref, "
    "entities (people, organisations, infrastructure), urgency, urgency_indicators, "
    "sentiment, sensitivity_signal, extracted_fields, inferred_fields, missing_fields. "
    "Never invent missing locations, dates, names, or facts. Return compact JSON only."
)
_INTAKE_PROMPT_VERSION = "intake-v2"

_SESSION_LOCK = threading.RLock()
_SESSION_DRAFTS: OrderedDict[str, dict[str, Any]] = OrderedDict()
_MAX_SESSION_DRAFTS = 512


def _copy_draft(draft: dict[str, Any]) -> dict[str, Any]:
    copied = dict(draft)
    for key in ("location", "entities", "policy_answers", "language_metadata", "transcription"):
        if isinstance(copied.get(key), dict):
            copied[key] = dict(copied[key])
    for key in (
        "missing_fields",
        "missing_essential_fields",
        "missing_optional_fields",
        "clarification_questions",
        "asked_fields",
        "extracted_fields",
        "inferred_fields",
        "urgency_indicators",
    ):
        if isinstance(copied.get(key), list):
            copied[key] = list(copied[key])
    return copied


def _get_session_draft(
    session_id: str | None,
    *,
    citizen_id: str | None = None,
) -> dict[str, Any] | None:
    if not session_id:
        return None
    with _SESSION_LOCK:
        draft = _SESSION_DRAFTS.get(session_id)
        if draft is None:
            return None
        owner = draft.get("_citizen_id")
        if citizen_id is not None and owner is not None and owner != citizen_id:
            raise ValueError("not_your_intake_session")
        return _copy_draft(draft)


def _save_session_draft(
    session_id: str | None,
    draft: dict[str, Any],
    *,
    citizen_id: str | None = None,
) -> None:
    if not session_id:
        return
    with _SESSION_LOCK:
        stored = _copy_draft(draft)
        if citizen_id is not None:
            stored["_citizen_id"] = citizen_id
        _SESSION_DRAFTS[session_id] = stored
        _SESSION_DRAFTS.move_to_end(session_id)
        while len(_SESSION_DRAFTS) > _MAX_SESSION_DRAFTS:
            _SESSION_DRAFTS.popitem(last=False)


def clear_intake_session_cache(session_id: str | None = None) -> None:
    """Clear stored in-memory intake draft(s) (primarily for tests)."""
    with _SESSION_LOCK:
        if session_id is None:
            _SESSION_DRAFTS.clear()
        else:
            _SESSION_DRAFTS.pop(session_id, None)


def _infer_location_from_text(text: str) -> dict[str, str]:
    """Extract only explicit locality/taluka mentions without inventing locations."""
    location: dict[str, str] = {}
    lower = text.lower()
    for marker in ("near ", "at ", "in ", "ward ", "मोहल्ला ", "वस्ती "):
        idx = lower.find(marker)
        if idx != -1:
            snippet = text[idx:].split(".")[0].split(",")[0].strip()
            if snippet and len(snippet) <= 80:
                location["locality"] = snippet
                break
    for marker in ("taluka ", "तालुका "):
        idx = lower.find(marker)
        if idx != -1:
            snippet = text[idx:].split(".")[0].split(",")[0].strip()
            if snippet and len(snippet) <= 80:
                location["taluka"] = snippet
                break
    return location


def _deterministic_intake_fallback(
    *,
    text: str,
    language_info: dict[str, Any],
    fallback_reason: str,
    input_source: str,
) -> dict[str, Any]:
    """Deterministic EN/HI/MR keyword extraction when the LLM provider is unavailable."""
    lower = text.lower()
    if any(k in lower for k in ("streetlight", "electricity", "power", "वीज", "बिजली", "bijli", "vij")):
        category = "electricity"
    elif any(k in lower for k in ("pothole", "road", "street", "road repair", "रस्ता", "सड़क", "खड्डा", "गड्ढा", "rasta", "sadak", "khadda")):
        category = "road_repair"
    elif any(k in lower for k in ("water", "pipe", "leak", "पाणी", "पानी", "गळती", "paani", "pani")):
        category = "water_supply"
    elif "light" in lower:
        category = "electricity"
    elif any(k in lower for k in ("garbage", "trash", "waste", "कचरा", "kachra")):
        category = "garbage_collection"
    else:
        category = "other"

    sensitive = any(
        k in lower for k in ("domestic", "harassment", "threat", "violence", "छळ", "धमकी")
    )
    urgency_indicators = [
        kw for kw in ("urgent", "immediate", "emergency", "critical", "तत्काल", "त्वरीत") if kw in lower
    ]
    urgency = "high" if urgency_indicators else None
    location = _infer_location_from_text(text)

    extracted = ["summary", "detailed_description"]
    if location:
        extracted.append("location")
    if urgency:
        extracted.append("urgency")

    return {
        "language": language_info["detected_language"],
        "language_metadata": language_info,
        "original_text": text,
        "normalized_text_en": text,
        "category_id": category,
        "location": location,
        "incident_time_ref": None,
        "entities": {"people": [], "organisations": [], "infrastructure": []},
        "urgency": urgency,
        "urgency_indicators": urgency_indicators,
        "sensitive": sensitive,
        "sentiment": "neutral",
        "summary": text[:100],
        "detailed_description": text,
        "sensitivity_signal": sensitive,
        "policy_answers": {},
        "extracted_fields": extracted,
        "inferred_fields": ["category_id"] if category != "other" else [],
        "input_source": input_source,
        "provider": "intake-fallback",
        "is_mock": True,
        "is_fallback": True,
        "fallback_reason": fallback_reason,
    }


def _compute_missing_and_clarifications(
    draft: dict[str, Any],
    *,
    language: str,
    prior_asked: list[str],
) -> tuple[list[str], list[str], list[str], list[str]]:
    """Separate essential vs optional missing fields and generate non-repetitive questions."""
    missing_essential: list[str] = []
    missing_optional: list[str] = []

    category = draft.get("category_id")
    if not category or category == "other":
        missing_essential.append("category")

    loc = draft.get("location") if isinstance(draft.get("location"), dict) else {}
    if not any(loc.get(k) for k in ("locality", "taluka", "landmark", "address")):
        missing_essential.append("location")

    if not draft.get("urgency"):
        missing_optional.append("urgency")
    if not draft.get("incident_time_ref"):
        missing_optional.append("incident_date")

    question_lang = language if language in SUPPORTED_LANGUAGES else "en"
    questions = get_missing_fields_templates(
        missing_essential,
        question_lang,
        asked_fields=prior_asked,
    )
    asked_now = list(prior_asked)
    for field in missing_essential:
        if field not in asked_now:
            asked_now.append(field)

    return missing_essential, missing_optional, questions, asked_now


def _merge_drafts(previous: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, Any]:
    """Merge a new extraction turn into an existing draft without losing confirmed details."""
    if not previous:
        return current

    merged = dict(current)

    prev_text = previous.get("original_text", "")
    curr_text = current.get("original_text", "")
    if prev_text and curr_text and curr_text not in prev_text:
        merged["original_text"] = f"{prev_text}\n{curr_text}"
        merged["detailed_description"] = merged["original_text"]
        if previous.get("summary"):
            merged["summary"] = previous["summary"]

    prev_cat = previous.get("category_id")
    curr_cat = current.get("category_id")
    prev_missing = previous.get("missing_essential_fields") or []
    is_location_followup = "location" in prev_missing and "category" not in prev_missing
    if prev_cat and prev_cat != "other" and (not curr_cat or curr_cat == "other" or is_location_followup):
        merged["category_id"] = prev_cat

    prev_loc = previous.get("location") if isinstance(previous.get("location"), dict) else {}
    curr_loc = current.get("location") if isinstance(current.get("location"), dict) else {}
    merged_loc = {**prev_loc}
    for k, v in curr_loc.items():
        if v:
            merged_loc[k] = v
    merged["location"] = merged_loc

    if not merged.get("incident_time_ref") and previous.get("incident_time_ref"):
        merged["incident_time_ref"] = previous["incident_time_ref"]
    if not merged.get("urgency") and previous.get("urgency"):
        merged["urgency"] = previous["urgency"]
    if previous.get("sensitivity_signal"):
        merged["sensitivity_signal"] = True
        merged["sensitive"] = True

    prev_lang = previous.get("language")
    if prev_lang in SUPPORTED_LANGUAGES and merged.get("language") == "unknown":
        merged["language"] = prev_lang

    return merged


async def intake_extraction(
    *,
    text: str,
    language: str = "en",
    session_id: str | None = None,
    citizen_id: str | None = None,
    turn_id: str | None = None,
    previous_draft: dict[str, Any] | None = None,
    turn_history: list[dict[str, str]] | None = None,
    input_source: str = "text",
    transcription_metadata: dict[str, Any] | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Extract structured intake fields from citizen text or transcript with multi-turn support."""
    started_at = time.monotonic()
    normalized_text = normalize_complaint_text(text)
    lang_info = identify_language(normalized_text, declared_language=language)
    effective_lang = (
        lang_info["detected_language"]
        if lang_info["detected_language"] in SUPPORTED_LANGUAGES
        else (language if language in SUPPORTED_LANGUAGES else "en")
    )

    prior = (
        previous_draft
        if previous_draft is not None
        else _get_session_draft(session_id, citizen_id=citizen_id)
    )
    if prior is not None and turn_id and prior.get("last_turn_id") == turn_id:
        return _copy_draft(prior)

    extra_untrusted: dict[str, str] = {"declared_language": language}
    if prior is not None:
        extra_untrusted["prior_summary"] = str(prior.get("summary", ""))
        if prior.get("category_id"):
            extra_untrusted["prior_category"] = str(prior["category_id"])
    if turn_history:
        extra_untrusted["prior_turns"] = "\n".join(
            f"{t.get('role', 'user')}: {t.get('content', '')}" for t in turn_history[-4:]
        )

    prompt = build_safe_messages(
        system_prompt=_INTAKE_SYSTEM_PROMPT,
        user_text=normalized_text or text,
        untrusted_label="complaint_text",
        extra_untrusted=extra_untrusted,
    )

    try:
        result = await chat_completion(
            messages=prompt,
            response_format={"type": "json_object"},
            max_tokens=400,
            prompt_version=_INTAKE_PROMPT_VERSION,
            trace_id=trace_id,
        )
        parsed = validate_structured_json(
            result.get("content", ""),
            required_keys=("category_id",),
        )
        parsed.setdefault("language", effective_lang)
        parsed["language_metadata"] = lang_info
        parsed["original_text"] = text
        parsed.setdefault("normalized_text_en", normalized_text or text)
        parsed.setdefault("summary", (normalized_text or text)[:100])
        parsed.setdefault("detailed_description", normalized_text or text)
        if not isinstance(parsed.get("location"), dict) or not parsed["location"]:
            parsed["location"] = _infer_location_from_text(normalized_text or text)
        parsed.setdefault("incident_time_ref", None)
        parsed.setdefault("entities", {"people": [], "organisations": [], "infrastructure": []})
        parsed.setdefault("urgency", None)
        parsed.setdefault("urgency_indicators", [])
        parsed.setdefault("sensitive", False)
        parsed.setdefault("sentiment", "neutral")
        parsed.setdefault("sensitivity_signal", bool(parsed.get("sensitive", False)))
        parsed.setdefault("policy_answers", {})
        parsed.setdefault("extracted_fields", ["category_id", "summary"])
        parsed.setdefault("inferred_fields", [])
        parsed["input_source"] = input_source
        parsed["provider"] = result.get("provider", "mock")
        parsed["is_mock"] = bool(result.get("is_mock", False))
        parsed["is_fallback"] = bool(result.get("is_fallback", False))
        if result.get("fallback_reason") is not None:
            parsed["fallback_reason"] = result["fallback_reason"]
    except (
        LLMBudgetExceeded,
        LLMProviderError,
        LLMMalformedResponseError,
        KeyError,
        TypeError,
        ValueError,
        OSError,
        RuntimeError,
    ) as exc:
        logger.warning(
            "Intake extraction falling back due to error_type=%s",
            type(exc).__name__,
        )
        parsed = _deterministic_intake_fallback(
            text=normalized_text or text,
            language_info=lang_info,
            fallback_reason=type(exc).__name__,
            input_source=input_source,
        )
        parsed["original_text"] = text

    if transcription_metadata is not None:
        parsed["transcription"] = dict(transcription_metadata)

    merged = _merge_drafts(prior, parsed)
    prior_asked = list(prior.get("asked_fields", [])) if prior else []
    missing_essential, missing_optional, questions, asked_now = _compute_missing_and_clarifications(
        merged,
        language=effective_lang,
        prior_asked=prior_asked,
    )
    merged["missing_essential_fields"] = missing_essential
    merged["missing_optional_fields"] = missing_optional
    merged["missing_fields"] = list(missing_essential)
    merged["ready_for_submission"] = len(missing_essential) == 0
    merged["clarification_questions"] = questions
    merged["asked_fields"] = asked_now
    if turn_id:
        merged["last_turn_id"] = turn_id

    _save_session_draft(session_id, merged, citizen_id=citizen_id)
    _record_intake_observability(
        trace_id=trace_id,
        provider=merged.get("provider", "unknown"),
        detected_language=effective_lang,
        started_at=started_at,
        fallback_used=bool(merged.get("is_fallback", False)),
        status="fallback" if merged.get("is_fallback") else "success",
        error_type=merged.get("fallback_reason"),
    )
    return merged


async def process_voice_intake(
    audio_bytes: bytes,
    *,
    filename: str | None = None,
    content_type: str | None = None,
    language_hint: str | None = None,
    duration_seconds: float | None = None,
    session_id: str | None = None,
    citizen_id: str | None = None,
    turn_id: str | None = None,
    previous_draft: dict[str, Any] | None = None,
    fallback_on_stt_error: bool = True,
    settings: Settings | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """End-to-end voice intake: validate -> transcribe -> language ID -> intake extraction."""
    stt_result = await transcribe_audio(
        audio_bytes,
        filename=filename,
        content_type=content_type,
        language_hint=language_hint,
        duration_seconds=duration_seconds,
        fallback_on_error=fallback_on_stt_error,
        settings=settings,
        trace_id=trace_id,
    )

    transcript = stt_result.get("transcript", "")
    transcription_meta = {
        "provider": stt_result.get("provider"),
        "model": stt_result.get("model"),
        "detected_language": stt_result.get("detected_language"),
        "is_mock": stt_result.get("is_mock", False),
        "is_fallback": stt_result.get("is_fallback", False),
        "fallback_reason": stt_result.get("fallback_reason"),
        "audio_metadata": stt_result.get("audio_metadata"),
    }

    # Never fabricate a grievance draft when real transcription failed/returned empty
    if not transcript.strip():
        return {
            "language": stt_result.get("detected_language", language_hint or "en"),
            "language_metadata": stt_result.get("language_metadata", {}),
            "original_text": "",
            "normalized_text_en": "",
            "category_id": None,
            "location": {},
            "missing_essential_fields": ["description", "category", "location"],
            "missing_optional_fields": [],
            "missing_fields": ["description", "category", "location"],
            "ready_for_submission": False,
            "transcription_failed": True,
            "input_source": "voice",
            "provider": stt_result.get("provider", "mock-fallback"),
            "is_mock": True,
            "is_fallback": True,
            "fallback_reason": stt_result.get("fallback_reason", "EmptyTranscript"),
            "transcription": transcription_meta,
        }

    return await intake_extraction(
        text=transcript,
        language=stt_result.get("detected_language", language_hint or "en"),
        session_id=session_id,
        citizen_id=citizen_id,
        turn_id=turn_id,
        previous_draft=previous_draft,
        input_source="voice",
        transcription_metadata=transcription_meta,
        trace_id=trace_id,
    )


def _record_intake_observability(
    *,
    trace_id: str | None,
    provider: str,
    detected_language: str,
    started_at: float,
    fallback_used: bool,
    status: str,
    error_type: str | None = None,
) -> None:
    duration_ms = int((time.monotonic() - started_at) * 1000)
    try:
        get_langfuse().record_llm_call(
            trace_id=trace_id,
            provider=provider,
            model=f"intake:{detected_language}",
            duration_ms=duration_ms,
            retry_count=0,
            cache_hit=False,
            fallback_used=fallback_used,
            status=status,
            error_type=error_type,
        )
    except Exception:  # noqa: BLE001
        logger.debug("Intake observability recording skipped due to internal error")
