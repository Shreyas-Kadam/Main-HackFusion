"""Multilingual language identification and text normalization for EN, HI, and MR.

Handles English, Hindi, Marathi, mixed-language (code-switched), and
transliterated Latin-script inputs without destroying names, addresses,
or local terminology.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

SUPPORTED_LANGUAGES = frozenset({"en", "hi", "mr"})

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")

# Marathi-specific Devanagari characters (ळ, ऱ, ॲ, ऑ) and high-signal tokens
_MARATHI_CHARS = frozenset({"ळ", "ऱ", "ॲ", "ऑ"})
_MARATHI_TOKENS = frozenset(
    {
        "आहे",
        "नाही",
        "माझ्या",
        "माझे",
        "रस्ता",
        "रस्त्यावर",
        "पाणी",
        "तक्रार",
        "कृपया",
        "येथे",
        "खड्डा",
        "गळती",
        "तालुका",
        "वस्ती",
        "तुटलेली",
        "झाली",
        "होत",
        "आणि",
        "जवळ",
        "वीज",
        "कचरा",
        "पुणे",
        "मोठा",
    }
)
_HINDI_TOKENS = frozenset(
    {
        "है",
        "हैं",
        "नहीं",
        "मेरे",
        "मेरा",
        "मेरी",
        "सड़क",
        "पानी",
        "शिकायत",
        "कृपया",
        "यहाँ",
        "यहा",
        "गड्ढा",
        "बिजली",
        "कचरा",
        "मोहल्ला",
        "तहसील",
        "टूटी",
        "हो",
        "रहा",
        "रही",
        "और",
        "पास",
        "बड़ा",
        "लीक",
    }
)

# Common transliterated (Latin-script) Hindi/Marathi grievance tokens
_TRANSLIT_MARATHI = frozenset(
    {"aahe", "ahe", "nahi", "majhya", "paani", "rasta", "khadda", "takrar", "vasti", "vij", "galti"}
)
_TRANSLIT_HINDI = frozenset(
    {"hai", "hain", "nahi", "mere", "mera", "paani", "pani", "sadak", "gaddha", "shikayat", "bijli", "mohalla", "tehsil"}
)
_ENGLISH_HINTS = frozenset(
    {"the", "is", "are", "was", "near", "road", "pothole", "water", "pipe", "leak", "street", "light", "garbage", "broken", "please", "ward", "days"}
)


def normalize_language_code(language: str | None) -> str:
    """Normalize language names/locales (e.g. 'marathi', 'mr-IN') to ISO 639-1 or 'unknown'."""
    if not language or not isinstance(language, str):
        return "unknown"
    cleaned = language.strip().lower().split("-")[0].split("_")[0]
    mapping = {
        "en": "en",
        "english": "en",
        "hi": "hi",
        "hindi": "hi",
        "mr": "mr",
        "marathi": "mr",
    }
    return mapping.get(cleaned, "unknown")


def normalize_complaint_text(text: str) -> str:
    """Normalize Unicode and whitespace while preserving original meaning, names, and addresses."""
    if not isinstance(text, str):
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _CONTROL_RE.sub("", cleaned)
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def identify_language(
    text: str,
    *,
    declared_language: str | None = None,
) -> dict[str, Any]:
    """Identify language (en/hi/mr/unknown), script, mixed-language, and uncertainty."""
    normalized = normalize_complaint_text(text)
    declared = normalize_language_code(declared_language)

    if not normalized:
        fallback = declared if declared in SUPPORTED_LANGUAGES else "unknown"
        return {
            "detected_language": fallback,
            "declared_language": declared,
            "confidence": 0.0,
            "script": "other",
            "is_mixed": False,
            "is_transliterated": False,
            "is_uncertain": True,
        }

    dev_count = len(_DEVANAGARI_RE.findall(normalized))
    latin_count = len(_LATIN_RE.findall(normalized))
    total_alpha = dev_count + latin_count

    if dev_count > 0 and latin_count > 0:
        script = "mixed"
    elif dev_count > 0:
        script = "devanagari"
    elif latin_count > 0:
        script = "latin"
    else:
        script = "other"

    tokens = set(re.findall(r"[\w\u0900-\u097F]+", normalized.lower()))

    if script in {"devanagari", "mixed"} and dev_count >= latin_count:
        mr_score = len(tokens & _MARATHI_TOKENS) + (2 if any(ch in normalized for ch in _MARATHI_CHARS) else 0)
        hi_score = len(tokens & _HINDI_TOKENS)

        if mr_score > hi_score:
            detected = "mr"
            conf = min(0.98, 0.72 + 0.06 * mr_score)
        elif hi_score > mr_score:
            detected = "hi"
            conf = min(0.98, 0.72 + 0.06 * hi_score)
        elif declared in {"mr", "hi"}:
            detected = declared
            conf = 0.65
        else:
            # Ambiguous Devanagari defaults cautiously to Hindi with uncertain flag
            detected = "hi"
            conf = 0.5

        return {
            "detected_language": detected,
            "declared_language": declared,
            "confidence": round(conf, 2),
            "script": script,
            "is_mixed": script == "mixed",
            "is_transliterated": False,
            "is_uncertain": conf < 0.65,
        }

    if script in {"latin", "mixed"} and total_alpha > 0:
        mr_tr = len(tokens & _TRANSLIT_MARATHI)
        hi_tr = len(tokens & _TRANSLIT_HINDI)
        en_score = len(tokens & _ENGLISH_HINTS)

        if (mr_tr > 0 or hi_tr > 0) and (mr_tr + hi_tr >= en_score):
            detected = "mr" if mr_tr > hi_tr else "hi"
            is_mixed = en_score > 0
            conf = min(0.85, 0.55 + 0.08 * max(mr_tr, hi_tr))
            return {
                "detected_language": detected,
                "declared_language": declared,
                "confidence": round(conf, 2),
                "script": script,
                "is_mixed": is_mixed,
                "is_transliterated": True,
                "is_uncertain": conf < 0.65,
            }

        if en_score > 0:
            is_mixed = (mr_tr + hi_tr) > 0 or script == "mixed"
            conf = min(0.95, 0.68 + 0.05 * en_score)
            return {
                "detected_language": "en",
                "declared_language": declared,
                "confidence": round(conf, 2),
                "script": script,
                "is_mixed": is_mixed,
                "is_transliterated": False,
                "is_uncertain": False,
            }

        # Short or ambiguous Latin input (e.g. a proper noun or unknown language)
        fallback = declared if declared in SUPPORTED_LANGUAGES else "unknown"
        return {
            "detected_language": fallback,
            "declared_language": declared,
            "confidence": 0.4,
            "script": script,
            "is_mixed": script == "mixed",
            "is_transliterated": False,
            "is_uncertain": True,
        }

    fallback = declared if declared in SUPPORTED_LANGUAGES else "unknown"
    return {
        "detected_language": fallback,
        "declared_language": declared,
        "confidence": 0.2,
        "script": script,
        "is_mixed": False,
        "is_transliterated": False,
        "is_uncertain": True,
    }
