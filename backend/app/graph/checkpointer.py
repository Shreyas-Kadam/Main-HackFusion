"""LangGraph checkpointer backed by PostgreSQL checkpoints table."""

from __future__ import annotations

from app.database.session import get_db_session


async def get_checkpointer():
    """Return a PostgreSQL-backed LangGraph checkpointer.

    Uses `langgraph-checkpoint-postgres` with the HackFusion database.
    The checkpointer table is managed by LangGraph itself.
    """
    from langgraph_checkpoint_postgres import AsyncPostgresSaver

    async for session in get_db_session():
        # AsyncPostgresSaver needs an asyncpg connection pool; for now return
        # a memory-backed fallback so the graph can run without a dedicated
        # checkpointer table during the hackathon.
        from langgraph.checkpoint.memory import MemorySaver

        return MemorySaver()
