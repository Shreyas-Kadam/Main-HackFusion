"""Repository layer for policy versions (Extension 1 slice file).

Shubham writes this slice file in Akash's repositories/ folder. Akash adds
the DB session wiring and migration. Until then, these methods are stubs
with stable signatures that the service/API layer can call.

Owned by Shubham.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime


class PolicyVersionRepository:
    """Repository for policy_versions table (migration 0002, Akash)."""

    def __init__(self, session=None) -> None:
        # session = Akash's SQLAlchemy async session when DB lands
        self.session = session

    async def get_by_version(self, version: str) -> Optional[Dict[str, Any]]:
        """Get a policy version record by version string."""
        return None

    async def get_active(self) -> Optional[Dict[str, Any]]:
        """Get the currently active policy version."""
        return None

    async def create(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a new policy version record."""
        return data

    async def update_status(
        self, version: str, status: str, error_summary: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Update a version's status (active|superseded|rejected)."""
        return None

    async def list_all(self) -> List[Dict[str, Any]]:
        """List all policy versions."""
        return []


class PolicyEvaluationRepository:
    """Repository for policy_evaluations table."""

    def __init__(self, session=None) -> None:
        self.session = session

    async def create(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Record a policy evaluation for a grievance."""
        return data

    async def list_by_grievance(self, grievance_id: str) -> List[Dict[str, Any]]:
        """List all evaluations for a grievance (audit trail)."""
        return []

    async def list_by_version(self, version: str) -> List[Dict[str, Any]]:
        """List all evaluations under a policy version."""
        return []


class LocalRuleRepository:
    """Repository for local_rules table (category+taluka overrides)."""

    def __init__(self, session=None) -> None:
        self.session = session

    async def get(self, category_id: str, taluka: str) -> Optional[Dict[str, Any]]:
        """Get the local rule for an exact category+taluka, if any."""
        return None

    async def list_all(self) -> List[Dict[str, Any]]:
        return []


class PolicyFieldRepository:
    """Repository for policy_fields table (intake questions per category)."""

    def __init__(self, session=None) -> None:
        self.session = session

    async def get_by_category(self, category_id: str) -> List[Dict[str, Any]]:
        """Get required fields/questions for a category."""
        return []
