"""Rule-based sensitive keyword pre-screen.

Multilingual keyword and pattern lists (English, Hindi, Marathi and
romanised forms).  A match sets keyword_sensitive=true.  Runs before any
text leaves the backend for a chat or embedding model.
"""

from __future__ import annotations

from app.agents.rule_based.keywords.en import SENSITIVE_KEYWORDS as EN_KEYWORDS
from app.agents.rule_based.keywords.hi import SENSITIVE_KEYWORDS as HI_KEYWORDS
from app.agents.rule_based.keywords.mr import SENSITIVE_KEYWORDS as MR_KEYWORDS

ALL_KEYWORDS = EN_KEYWORDS + HI_KEYWORDS + MR_KEYWORDS


def prescreen(text: str) -> dict:
    """Screen text for sensitive keywords.

    Returns {keyword_sensitive: bool, matched_keywords: [...], reason: str}
    """
    lower = text.lower()
    matched = [kw for kw in ALL_KEYWORDS if kw.lower() in lower]
    return {
        "keyword_sensitive": len(matched) > 0,
        "matched_keywords": matched,
        "reason": "sensitive keyword matched" if matched else "no sensitive keywords",
    }
