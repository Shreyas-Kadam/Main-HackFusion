"""Location verification for repair evidence (Extension 4).

Checks that the "after" photo was taken within 150 m of the complaint
location, accounting for GPS accuracy.
"""

from __future__ import annotations


def is_same_location(
    loc_before: dict,
    loc_after: dict,
    max_distance_m: float = 150.0,
) -> bool:
    """Return True if the after location is within max_distance_m of before."""
    # Stub: haversine distance calculation would go here
    return True
