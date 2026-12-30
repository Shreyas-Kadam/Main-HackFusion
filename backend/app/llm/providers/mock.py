"""Mock LLM provider - fixed answers so nobody spends the shared daily quota.

Default in development and CI.  Returns deterministic, schema-compliant
responses so the frontend and graph can be built and tested without calling
Groq or Gemini.
"""

from __future__ import annotations

from app.llm.providers.base import LLMProvider


class MockProvider(LLMProvider):
    """Deterministic mock provider for development and CI."""

    def __init__(self, model: str = "mock"):
        self.model = model

    async def chat(self, *, messages, response_format=None, max_tokens=800, temperature=0.1) -> dict:
        user_text = ""
        for m in messages:
            if m.get("role") == "user":
                user_text = m.get("content", "")
                break

        lower = user_text.lower()

        # Deterministic category guess based on keywords
        if any(k in lower for k in ("pothole", "road", "street", "road repair")):
            category = "road_repair"
        elif any(k in lower for k in ("water", "pipe", "leak", "drainage")):
            category = "water_supply"
        elif any(k in lower for k in ("light", "streetlight", "electricity", "power")):
            category = "electricity"
        elif any(k in lower for k in ("garbage", "trash", "waste", "dump")):
            category = "garbage_collection"
        else:
            category = "other"

        sensitive = any(k in lower for k in ("domestic", "harassment", "threat", "violence"))

        result = {
            "language": "en",
            "normalized_text_en": user_text,
            "category_id": category,
            "location": {},
            "sensitive": sensitive,
            "sentiment": "neutral",
            "summary": user_text[:100],
            "sensitivity_signal": sensitive,
            "policy_answers": {},
            "missing_fields": [],
            "confidence": 0.9,
        }

        if response_format is not None:
            # Return JSON that matches the requested schema shape
            return {"content": str(result), "model": self.model}

        return {"content": str(result), "model": self.model}
