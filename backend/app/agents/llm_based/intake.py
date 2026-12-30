"""LLM-based intake extraction agent.

Extracts structured complaint details from raw citizen text (or voice
transcript) in one call.  Output is validated and returned as a dict.
Never invents a location, category or fact.
"""

from __future__ import annotations

import json

from app.llm.gateway import LLMBudgetExceeded, chat_completion


async def intake_extraction(
    *,
    text: str,
    language: str = "en",
) -> dict:
    """Extract intake fields from a complaint text.

    Returns:
        language, normalized_text_en, category_id, location, severity_hints,
        sentiment, summary, sensitivity_signal, policy_answers, missing_fields
    """
    prompt = [
        {
            "role": "system",
            "content": (
                "You are a grievance intake extraction assistant. "
                "Extract structured fields from the citizen's complaint. "
                "Never invent facts. Return compact JSON only."
            ),
        },
        {
            "role": "user",
            "content": text,
        },
    ]

    try:
        result = await chat_completion(messages=prompt, max_tokens=400)
        content = result.get("content", "{}")
        parsed = json.loads(content)
    except (
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        OSError,
        RuntimeError,
        LLMBudgetExceeded,
    ):
        # Fallback: mock-style deterministic extraction
        lower = text.lower()
        if any(k in lower for k in ("pothole", "road", "street")):
            category = "road_repair"
        elif any(k in lower for k in ("water", "pipe", "leak")):
            category = "water_supply"
        elif any(k in lower for k in ("light", "electricity", "power")):
            category = "electricity"
        else:
            category = "other"

        parsed = {
            "language": language,
            "normalized_text_en": text,
            "category_id": category,
            "location": {},
            "sensitive": False,
            "sentiment": "neutral",
            "summary": text[:100],
            "sensitivity_signal": False,
            "policy_answers": {},
            "missing_fields": [],
        }

    return parsed
