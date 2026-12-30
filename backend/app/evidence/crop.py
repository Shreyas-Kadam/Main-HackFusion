"""Crop detection for repair evidence (Extension 4).

Detects whether a photo is a cropped copy of another using feature matching.
"""

from __future__ import annotations


def is_likely_crop(image_a_bytes: bytes, image_b_bytes: bytes, threshold: float = 0.8) -> bool:
    """Return True if image_b appears to be a cropped copy of image_a."""
    # Stub: OpenCV feature matching would go here
    return False
