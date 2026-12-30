"""Evidence package exports."""

from app.evidence.crop import is_likely_crop
from app.evidence.fingerprint import compute_fingerprint, hamming_distance
from app.evidence.location import is_same_location
from app.evidence.verdict import verify_evidence

__all__ = [
    "compute_fingerprint",
    "hamming_distance",
    "is_likely_crop",
    "is_same_location",
    "verify_evidence",
]
