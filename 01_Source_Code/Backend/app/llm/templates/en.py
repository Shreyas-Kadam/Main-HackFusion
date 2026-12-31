"""Clarification question templates in English, Hindi and Marathi.

Used by the intake flow when required details are missing from the LLM
extraction.  Each template is keyed by the missing field name.
"""

from __future__ import annotations

TEMPLATES: dict[str, dict[str, str]] = {
    "category": {
        "en": "Which category does this complaint belong to? (e.g. road, water, electricity, garbage)",
        "hi": "यह शिकायत किस श्रेणी में आती है? (जैसे: सड़क, पानी, बिजली, कूड़ा)",
        "mr": "हा तक्रार कोणत्या श्रेणीत येतो? (उदा. रस्ता, पाणी, विज, कचरा)",
    },
    "location": {
        "en": "Where exactly is the problem? Please provide locality and taluka.",
        "hi": "समस्या कहाँ है? कृपया मोहल्ला और तहसील बताएं।",
        "mr": "समस्या कुठे आहे? कृपया वस्ती आणि तालुका सांगा.",
    },
    "severity": {
        "en": "How severe is this issue? (low, medium, high, critical)",
        "hi": "यह समस्या कितनी गंभीर है? (कम, मध्यम, अधिक, गंभीर)",
        "mr": "हा प्रश्न किती गंभीर आहे? (कमी, मध्यम, जास्त, अतिगंभीर)",
    },
    "urgency": {
        "en": "Is this urgent? Does it need immediate attention?",
        "hi": "क्या यह तत्काल ध्यान देने योग्य है?",
        "mr": "हे त्वरीत लक्ष देण्यासारखे आहे का?",
    },
}


def get_template(field: str, language: str = "en") -> str:
    """Return the clarification template for a field and language."""
    field_templates = TEMPLATES.get(field, {})
    return field_templates.get(language, field_templates.get("en", "Please provide more details."))


def get_missing_fields_templates(
    missing_fields: list[str], language: str = "en"
) -> list[str]:
    """Return clarification templates for all missing fields."""
    return [get_template(f, language) for f in missing_fields]
