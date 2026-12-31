"""Evidence verdict (Extension 4).

Combines fingerprint, crop, location and time checks into a verdict:
PLAUSIBLE, NEEDS_MORE_EVIDENCE, or SUSPICIOUS.
"""

from __future__ import annotations

from app.evidence.crop import is_likely_crop
from app.evidence.fingerprint import compute_fingerprint, hamming_distance
from app.evidence.location import is_same_location


async def verify_evidence(
    *,
    grievance_id: str,
    evidence_id: str,
    before_bytes: bytes | None = None,
    after_bytes: bytes | None = None,
    before_location: dict | None = None,
    after_location: dict | None = None,
    before_time=None,
    after_time=None,
) -> dict:
    """Verify repair evidence and return a verdict.

    Returns {verdict, matched: [...], suspicious: [...], uncertain: [...]}
    """
    matched = []
    suspicious = []
    uncertain = []

    # Fingerprint check
    if before_bytes and after_bytes:
        fp_before = compute_fingerprint(before_bytes)
        fp_after = compute_fingerprint(after_bytes)
        dist = hamming_distance(fp_before, fp_after)
        if dist < 5:
            suspicious.append("before and after photos are near-identical (possible reuse)")
        else:
            matched.append("photo fingerprints differ as expected")

    # Crop check
    if before_bytes and after_bytes and is_likely_crop(before_bytes, after_bytes):
        suspicious.append("after photo appears to be a cropped copy of before")

    # Location check
    if before_location and after_location and not is_same_location(before_location, after_location):
        suspicious.append("after photo location is more than 150 m from complaint location")

    # Time check
    if before_time and after_time and after_time < before_time:
        suspicious.append("after photo is older than the complaint photo")

    if suspicious:
        verdict = "SUSPICIOUS"
    elif uncertain:
        verdict = "NEEDS_MORE_EVIDENCE"
    else:
        verdict = "PLAUSIBLE"

    return {
        "grievance_id": grievance_id,
        "evidence_id": evidence_id,
        "verdict": verdict,
        "matched": matched,
        "suspicious": suspicious,
        "uncertain": uncertain,
    }
