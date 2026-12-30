"""Rule-based sensitive keyword & prompt-injection pre-screen.

Multilingual keyword and pattern lists (English, Hindi, Marathi and
romanised forms).  Runs before any text leaves the backend for a chat
or embedding model.
"""

from __future__ import annotations

from app.agents.rule_based.keywords.en import SENSITIVE_KEYWORDS as EN_KEYWORDS
from app.agents.rule_based.keywords.hi import SENSITIVE_KEYWORDS as HI_KEYWORDS
from app.agents.rule_based.keywords.mr import SENSITIVE_KEYWORDS as MR_KEYWORDS
from app.llm.safety import detect_prompt_injection

ALL_KEYWORDS = EN_KEYWORDS + HI_KEYWORDS + MR_KEYWORDS


def prescreen(text: str) -> dict:
    """Screen text for sensitive keywords and prompt-injection attempts."""
    lower = text.lower()
    matched = [kw for kw in ALL_KEYWORDS if kw.lower() in lower]
    inj = detect_prompt_injection(text, source="complaint_text")
    return {
        "keyword_sensitive": len(matched) > 0,
        "matched_keywords": matched,
        "injection_flagged": inj.injection_flagged,
        "injection_matches": inj.injection_matches,
        "quoted_injection": inj.quoted_injection,
        "risk_level": inj.risk_level,
        "reason": "sensitive keyword matched" if matched else "no sensitive keywords",
    }
