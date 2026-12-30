"""Image fingerprinting for repair evidence (Extension 4).

Compares image hashes to detect reused photos across different grievances.
"""

from __future__ import annotations

import hashlib
from io import BytesIO

from PIL import Image


def compute_fingerprint(image_bytes: bytes) -> str:
    """Compute a perceptual hash fingerprint for an image.

    Returns a hex string that can be compared across images to detect
    reused or near-duplicate photos.
    """
    img = Image.open(BytesIO(image_bytes)).convert("L").resize((8, 8), Image.Resampling.LANCZOS)
    pixels = list(img.getdata())
    avg = sum(pixels) / len(pixels)
    bits = "".join("1" if p > avg else "0" for p in pixels)
    return hex(int(bits, 2))[2:].zfill(16)


def hamming_distance(hash1: str, hash2: str) -> int:
    """Hamming distance between two hex fingerprints."""
    n1 = int(hash1, 16)
    n2 = int(hash2, 16)
    return bin(n1 ^ n2).count("1")
