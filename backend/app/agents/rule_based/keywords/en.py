"""English sensitive keyword list.

Multilingual keyword lists for the sensitive pre-screen. Keywords here
trigger keyword_sensitive=True and route the complaint to restricted
human review (no auto-resolution).

Owned by Shubham. Reviewed against the official Category Master.
"""

SENSITIVE_KEYWORDS = [
    # Violence / threat
    "threat",
    "threaten",
    "violence",
    "violent",
    "attack",
    "weapon",
    "bomb",
    "kill",
    "murder",
    "assault",
    "harm",
    # Corruption / bribery
    "bribe",
    "bribery",
    "corruption",
    "kickback",
    # Harassment / abuse
    "harass",
    "harassment",
    "abuse",
    "abusive",
    # Discrimination
    "caste",
    "discriminat",
    "untouchab",
    # Other sensitive civic issues
    "domestic violence",
    "sexual harassment",
    "land grabbing",
    "illegal encroachment",
    "ghost worker",
    "embezzlement",
]
