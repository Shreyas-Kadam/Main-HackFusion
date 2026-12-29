"""Policy parser — Phase 0 stub.

Parses policy version files (CSV/JSON from the organisers' HackFusion_Policy_Updates pack),
validates them, and checks citizen answers against required fields.

`check_answers(category_id, answers)` returns (missing, invalid) field lists.

Real implementation (H9): loads fields.csv, policy_cases.csv, local_rules.csv,
validates structure, reports errors with file/line/reason.

Owned by Shubham.
"""

from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass


@dataclass
class PolicyFile:
    """A single policy configuration file."""

    name: str
    path: str
    content: str
    line_count: int


@dataclass
class PolicyValidationResult:
    """Result of validating a complete policy version update."""

    valid: bool
    errors: List["PolicyValidationError"]
    version: str

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0


@dataclass
class PolicyValidationError:
    """A single validation error with file, line, and reason."""

    file: str
    line: int
    reason: str


def parse_policy_files(
    files: Dict[str, str],
    version: str,
) -> PolicyValidationResult:
    """Parse and validate all policy files for a version.

    Phase 0 stub: always valid, no errors.
    Real implementation (H9): checks duplicate IDs, unknown departments,
    unknown fields, unsafe closures (see Blueprint 27.1 bad V3 files).
    """
    return PolicyValidationResult(
        valid=True,
        errors=[],
        version=version,
    )


def check_answers(
    category_id: str,
    answers: Dict[str, Any],
    policy_version: Optional[str] = None,
) -> Tuple[List[str], List[str]]:
    """Check citizen-provided answers against required policy fields.

    Returns (missing, invalid) lists. Missing = required fields not provided.
    Invalid = provided values that fail validation.

    Phase 0 stub: no required fields, no invalid answers.
    Real implementation (H9): loads fields.csv for the category, validates
    each answer, returns missing/invalid lists.
    """
    return [], []


def get_required_fields(
    category_id: str,
    policy_version: Optional[str] = None,
) -> List[str]:
    """Return the list of required answer fields for a category."""
    return []
