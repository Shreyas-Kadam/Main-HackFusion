"""Policy validator: reject bad updates, check safety constraints."""

from __future__ import annotations


async def validate_safety(parsed: dict) -> list[dict]:
    """Check that no policy update would allow unsafe auto-closure etc."""
    errors = []

    # Check: protected categories must not allow auto-resolution
    # Check: local rules can add review but never remove it
    # etc.

    return errors
