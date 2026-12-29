"""Sensitive keyword pre-screen — Phase 1.

Rule-based agent with 0 model calls. Runs before any complaint text reaches
a chat or embedding model. Multilingual keyword and pattern lists (English,
Hindi, Marathi and romanised forms). A match sets keyword_sensitive=True.

Owned by Shubham. Consumed by the policy gate node.
"""

from typing import Any, Dict, List, Set
import re

from app.agents.rule_based.keywords.en import SENSITIVE_KEYWORDS as EN_KEYWORDS
from app.agents.rule_based.keywords.hi import SENSITIVE_KEYWORDS as HI_KEYWORDS
from app.agents.rule_based.keywords.mr import SENSITIVE_KEYWORDS as MR_KEYWORDS

# Compile once at import time
_ALL_KEYWORDS: Set[str] = set()
for _kw_list in (EN_KEYWORDS, HI_KEYWORDS, MR_KEYWORDS):
    for _kw in _kw_list:
        _ALL_KEYWORDS.add(_kw.lower())

_KEYWORD_PATTERNS = [re.compile(re.escape(kw), re.IGNORECASE) for kw in _ALL_KEYWORDS]


def screen(text: str) -> Dict[str, Any]:
    """Screen text for sensitive keywords.

    Returns:
        {
            "keyword_sensitive": bool,
            "matched_keywords": [str],
            "skip_model_calls": bool,   # True -> manual form, no chat/embedding
        }
    """
    if not text:
        return {
            "keyword_sensitive": False,
            "matched_keywords": [],
            "skip_model_calls": False,
        }

    lowered = text.lower()
    matched = [kw for kw in _ALL_KEYWORDS if kw in lowered]
    keyword_sensitive = len(matched) > 0

    return {
        "keyword_sensitive": keyword_sensitive,
        "matched_keywords": matched,
        "skip_model_calls": keyword_sensitive,
    }


def should_bypass_model(text: str) -> bool:
    """Convenience: True if text should skip all chat/embedding calls."""
    return screen(text)["skip_model_calls"]
