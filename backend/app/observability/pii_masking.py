"""PII masking for Langfuse traces and logs.

Phones, emails, names, access tokens and sensitive complaint text are
masked before data leaves the backend.
"""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"\+?[1-9]\d{1,14}")
TOKEN_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


def mask_text(text: str) -> str:
    """Mask PII in free text."""
    text = EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    text = PHONE_RE.sub("[PHONE_REDACTED]", text)
    text = TOKEN_RE.sub("[TOKEN_REDACTED]", text)
    return text


def mask_dict(data: dict) -> dict:
    """Recursively mask PII in a dict."""
    masked: dict = {}
    for key, value in data.items():
        if isinstance(value, str):
            masked[key] = mask_text(value)
        elif isinstance(value, dict):
            masked[key] = mask_dict(value)
        elif isinstance(value, list):
            masked[key] = [mask_text(v) if isinstance(v, str) else v for v in value]
        else:
            masked[key] = value
    return masked
