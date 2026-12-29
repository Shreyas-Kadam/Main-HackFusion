"""LangGraph checkpointer — Phase 0 stub.

Durable PostgreSQL-backed checkpoints for human-review pauses.
Real implementation: langgraph-checkpoint-postgres PostgresSaver wired
to the Supabase DATABASE_URL (Akash owns the connection).

Shubham owns this file; provides the interface Akash's workers use.
"""

from typing import Any, Dict, Optional


class GrievanceCheckpointer:
    """Stub checkpointer interface.

    Real implementation (H16): PostgresSaver from
    langgraph-checkpoint-postgres, using a dedicated checkpoints table.
    """

    def __init__(self, connection_string: Optional[str] = None) -> None:
        self.connection_string = connection_string
        self._stored: Dict[str, Dict[str, Any]] = {}

    async def get(self, thread_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a checkpoint by thread ID (grievance ID)."""
        return self._stored.get(thread_id)

    async def put(self, thread_id: str, state: Dict[str, Any]) -> None:
        """Persist a checkpoint for a thread ID."""
        self._stored[thread_id] = dict(state)

    async def delete(self, thread_id: str) -> None:
        """Delete a checkpoint after workflow completion."""
        self._stored.pop(thread_id, None)
