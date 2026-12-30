"""Mock LLM provider - fixed answers so nobody spends the shared daily quota.

Default in development and CI.  Returns deterministic, schema-compliant
responses so the frontend and graph can be built and tested without calling
Groq or Gemini.
"""

from __future__ import annotations

import json
import re

from app.llm.language import identify_language
from app.llm.providers.base import LLMProvider

_COMPLAINT_BLOCK_RE = re.compile(
    r"<complaint_text>\r?\n(.*?)\r?\n</complaint_text>",
    re.DOTALL,
)


class MockProvider(LLMProvider):
    """Deterministic mock provider for development and CI."""

    provider_name: str = "mock"

    def __init__(self, model: str = "mock"):
        self.model = model

    async def chat(self, *, messages, response_format=None, max_tokens=800, temperature=0.1) -> dict:
        user_text = ""
        for m in messages:
            if m.get("role") == "user":
                user_text = m.get("content", "")
                break

        match = _COMPLAINT_BLOCK_RE.search(user_text)
        analysis_text = match.group(1) if match else user_text
        lower = analysis_text.lower()

        # Deterministic category guess based on keywords (EN/HI/MR)
        if any(k in lower for k in ("streetlight", "electricity", "power", "वीज", "बिजली")):
            category = "electricity"
        elif any(k in lower for k in ("pothole", "road", "street", "road repair", "रस्ता", "सड़क", "खड्डा")):
            category = "road_repair"
        elif any(k in lower for k in ("water", "pipe", "leak", "drainage", "पाणी", "पानी", "गळती")):
            category = "water_supply"
        elif "light" in lower:
            category = "electricity"
        elif any(k in lower for k in ("garbage", "trash", "waste", "dump", "कचरा")):
            category = "garbage_collection"
        else:
            category = "other"

        sensitive = any(k in lower for k in ("domestic", "harassment", "threat", "violence"))
        lang_info = identify_language(analysis_text)
        detected_lang = (
            lang_info["detected_language"]
            if lang_info["detected_language"] != "unknown"
            else "en"
        )

        result = {
            "language": detected_lang,
            "normalized_text_en": analysis_text,
            "category_id": category,
            "location": {},
            "sensitive": sensitive,
            "sentiment": "neutral",
            "summary": analysis_text[:100],
            "sensitivity_signal": sensitive,
            "policy_answers": {},
            "missing_fields": [],
            "confidence": 0.9,
        }

        payload = json.dumps(result)
        return {
            "content": payload,
            "model": self.model,
            "provider": self.provider_name,
            "usage": None,
        }
