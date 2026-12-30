"""LLM-based intake extraction agent.

Extracts structured complaint details from raw citizen text (or voice
transcript) in one call.  Output is validated and returned as a dict.
Never invents a location, category or fact.
"""

from __future__ import annotations

import logging

from app.llm.errors import (
    LLMBudgetExceeded,
    LLMMalformedResponseError,
    LLMProviderError,
)
from app.llm.gateway import chat_completion
from app.llm.safety import build_safe_messages, validate_structured_json

logger = logging.getLogger(__name__)

_INTAKE_SYSTEM_PROMPT = (
    "You are a grievance intake extraction assistant. "
    "Extract structured fields from the citizen's complaint (English, Hindi, or Marathi). "
    "Never invent facts, locations, or categories. Return compact JSON only."
)
_INTAKE_PROMPT_VERSION = "intake-v1"


def _deterministic_intake_fallback(
    *,
    text: str,
    language: str,
    fallback_reason: str,
) -> dict:
    """Deterministic EN/HI/MR keyword fallback when the LLM provider is unavailable."""
    lower = text.lower()
    if any(k in lower for k in ("streetlight", "electricity", "power", "वीज", "बिजली")):
        category = "electricity"
    elif any(k in lower for k in ("pothole", "road", "street", "रस्ता", "सड़क", "खड्डा")):
        category = "road_repair"
    elif any(k in lower for k in ("water", "pipe", "leak", "पाणी", "पानी", "गळती")):
        category = "water_supply"
    elif "light" in lower:
        category = "electricity"
    elif any(k in lower for k in ("garbage", "trash", "waste", "कचरा")):
        category = "garbage_collection"
    else:
        category = "other"

    sensitive = any(
        k in lower for k in ("domestic", "harassment", "threat", "violence", "छळ", "धमकी")
    )

    return {
        "language": language,
        "normalized_text_en": text,
        "category_id": category,
        "location": {},
        "sensitive": sensitive,
        "sentiment": "neutral",
        "summary": text[:100],
        "sensitivity_signal": sensitive,
        "policy_answers": {},
        "missing_fields": [],
        "provider": "intake-fallback",
        "is_mock": True,
        "is_fallback": True,
        "fallback_reason": fallback_reason,
    }


async def intake_extraction(
    *,
    text: str,
    language: str = "en",
    trace_id: str | None = None,
) -> dict:
    """Extract intake fields from a complaint text.

    Returns:
        language, normalized_text_en, category_id, location, severity_hints,
        sentiment, summary, sensitivity_signal, policy_answers, missing_fields,
        plus explicit provider/mock/fallback provenance metadata.
    """
    prompt = build_safe_messages(
        system_prompt=_INTAKE_SYSTEM_PROMPT,
        user_text=text,
        untrusted_label="complaint_text",
        extra_untrusted={"declared_language": language},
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
        parsed.setdefault("language", language)
        parsed.setdefault("normalized_text_en", text)
        parsed.setdefault("location", {})
        parsed.setdefault("sensitive", False)
        parsed.setdefault("sentiment", "neutral")
        parsed.setdefault("summary", text[:100])
        parsed.setdefault("sensitivity_signal", bool(parsed.get("sensitive", False)))
        parsed.setdefault("policy_answers", {})
        parsed.setdefault("missing_fields", [])
        parsed["provider"] = result.get("provider", "mock")
        parsed["is_mock"] = bool(result.get("is_mock", False))
        parsed["is_fallback"] = bool(result.get("is_fallback", False))
        if result.get("fallback_reason") is not None:
            parsed["fallback_reason"] = result["fallback_reason"]
        return parsed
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
        return _deterministic_intake_fallback(
            text=text,
            language=language,
            fallback_reason=type(exc).__name__,
        )
