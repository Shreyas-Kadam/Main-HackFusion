"""LLM-based case retrieval (RAG) agent with real pgvector search.

Embeds the complaint and retrieves top-k similar historical cases using
pgvector cosine similarity. Evidence is not instruction or precedent.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db_session
from app.llm.embeddings import EmbeddingError, get_embedding_model
from app.llm.safety import detect_prompt_injection, wrap_untrusted_text


async def retrieve_historical_cases(
    *,
    text: str,
    category_id: str | None = None,
    department_id: str | None = None,
    top_k: int = 5,
    db_session: AsyncSession | None = None,
) -> dict:
    """Retrieve similar historical cases as evidence using pgvector.

    Returns {retrieved_cases: [...], embedding_ref: str, warnings: [...]}
    """
    embedding_model = get_embedding_model()
    try:
        query_vector = await embedding_model.embed_text(text)
    except (EmbeddingError, RuntimeError, ValueError, OSError) as exc:
        return {
            "retrieved_cases": [],
            "embedding_ref": None,
            "warnings": [f"retrieval unavailable: {exc!s}"],
            "error": str(exc),
        }

    # Format vector for pgvector SQL
    vector_str = "[" + ",".join(str(v) for v in query_vector) + "]"

    # Use the provided session or create a new one
    if db_session is not None:
        return await _run_retrieval(
            db_session, query_vector, vector_str, category_id, department_id, top_k
        )

    async for session in get_db_session():
        return await _run_retrieval(
            session, query_vector, vector_str, category_id, department_id, top_k
        )


async def _run_retrieval(
    session: AsyncSession,
    query_vector: list[float],
    vector_str: str,
    category_id: str | None,
    department_id: str | None,
    top_k: int,
) -> dict:
    """Execute the vector similarity search against historical_embeddings."""
    try:
        where_clauses = []
        params: dict[str, object] = {
            "query_vector": vector_str,
            "top_k": top_k,
        }
        join_cat = ""
        if department_id:
            join_cat = "JOIN grievance_categories gc ON gc.id = hg.category_id"
            where_clauses.append("gc.department_id = :department_id")
            params["department_id"] = department_id
        if category_id:
            where_clauses.append("hg.category_id = :category_id")
            params["category_id"] = category_id

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = text(f"""
            SELECT hg.id, hg.source_case_id, hg.category_id, hg.taluka,
                   hg.locality, hg.resolution_summary, hg.status,
                   he.embedding <=> :query_vector AS distance
            FROM historical_embeddings he
            JOIN historical_grievances hg ON hg.id = he.historical_grievance_id
            {join_cat}
            {where_sql}
            ORDER BY he.embedding <=> :query_vector
            LIMIT :top_k
        """)
        result = await session.execute(sql, params)

        rows = result.all()
        retrieved = []
        for row in rows:
            summary_text = row.resolution_summary or ""
            scan_target = " ".join(
                part
                for part in (
                    summary_text,
                    row.locality or "",
                    row.taluka or "",
                    row.source_case_id or "",
                    row.status or "",
                )
                if part
            )
            inj = detect_prompt_injection(scan_target)
            retrieved.append({
                "historical_grievance_id": str(row.id),
                "source_case_id": row.source_case_id,
                "category_id": row.category_id,
                "taluka": row.taluka,
                "locality": row.locality,
                "resolution_summary": row.resolution_summary,
                "wrapped_resolution_summary": wrap_untrusted_text(
                    summary_text, label="retrieved_historical_case"
                ),
                "status": row.status,
                "similarity": 1.0 - float(row.distance),
                "untrusted": True,
                "injection_flagged": bool(inj.injection_flagged),
                "injection_matches": list(inj.injection_matches),
            })

        return {
            "retrieved_cases": retrieved,
            "embedding_ref": None,
            "warnings": [],
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "retrieved_cases": [],
            "embedding_ref": None,
            "warnings": [f"retrieval unavailable: {exc!s}"],
        }
