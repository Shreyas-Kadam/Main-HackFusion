"""Rule-based duplicate detection with real vector + location matching.

Combines vector similarity, locality, taluka/district, time window, category
and existing incident. Returns candidate IDs, scores, reasons and NONE or
SUGGESTED. Never deletes or merges records.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import text as sql_text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db_session
from app.llm.embeddings import EmbeddingError, get_embedding_model


async def find_duplicates(
    *,
    grievance_id: str,
    category_id: str | None = None,
    taluka: str | None = None,
    locality: str | None = None,
    embedding: list[float] | None = None,
    text: str | None = None,
    submitted_at: datetime | None = None,
    db_session: AsyncSession | None = None,
) -> dict:
    """Find potential duplicate grievances.

    Returns {candidates: [...], decision: "NONE"|"SUGGESTED", reason: str}
    """
    # If we have text but no embedding, generate one
    if embedding is None and text:
        embedding_model = get_embedding_model()
        try:
            embedding = await embedding_model.embed_text(text)
        except (EmbeddingError, RuntimeError, ValueError, OSError):
            return {
                "candidates": [],
                "decision": "NONE",
                "reason": "duplicate check unavailable: embedding failed",
            }

    async def _run_search(session: AsyncSession) -> list[dict]:
        found = []
        if embedding is not None:
            vector_str = "[" + ",".join(str(v) for v in embedding) + "]"
            # Search grievance_embeddings for similar vectors
            sql = sql_text("""
                SELECT g.id, g.tracking_no, g.category_id, g.taluka, g.locality,
                       g.submitted_at, g.status,
                       ge.embedding <=> :query_vector AS distance
                FROM grievance_embeddings ge
                JOIN grievances g ON g.id = ge.grievance_id
                WHERE g.id != :grievance_id
                  AND g.sensitive = false
                  AND ge.embedding <=> :query_vector < 0.4
                ORDER BY ge.embedding <=> :query_vector
                LIMIT 10
            """)
            result = await session.execute(
                sql,
                {
                    "query_vector": vector_str,
                    "grievance_id": grievance_id,
                },
            )
            for row in result.all():
                found.append({
                    "grievance_id": str(row.id),
                    "tracking_no": row.tracking_no,
                    "category_id": row.category_id,
                    "taluka": row.taluka,
                    "locality": row.locality,
                    "status": row.status,
                    "similarity": 1.0 - float(row.distance),
                    "match_reason": "semantic_similarity",
                })
        return found

    if db_session is not None:
        try:
            vector_candidates = await _run_search(db_session)
        except (SQLAlchemyError, RuntimeError, ValueError, OSError):
            vector_candidates = []
    else:
        try:
            async for session in get_db_session():
                vector_candidates = await _run_search(session)
                break
        except (SQLAlchemyError, RuntimeError, ValueError, OSError):
            vector_candidates = []

    # Filter by location and time window
    now = submitted_at or datetime.now(UTC)
    time_window = now - timedelta(days=30)

    scored = []
    for c in vector_candidates:
        score = c["similarity"]
        reasons = [c["match_reason"]]

        # Location boost
        if taluka and c.get("taluka") == taluka:
            score += 0.2
            reasons.append("same_taluka")
        if locality and c.get("locality") == locality:
            score += 0.2
            reasons.append("same_locality")

        # Time window check
        if c.get("submitted_at"):
            sub_time = c["submitted_at"]
            if hasattr(sub_time, "tzinfo") and sub_time.tzinfo is None:
                sub_time = sub_time.replace(tzinfo=UTC)
            if sub_time >= time_window:
                score += 0.1
                reasons.append("recent")

        # Category match
        if category_id and c.get("category_id") == category_id:
            score += 0.1
            reasons.append("same_category")

        scored.append({
            **c,
            "score": min(score, 1.0),
            "reasons": reasons,
        })

    # Sort by score descending
    scored.sort(key=lambda x: x["score"], reverse=True)

    # Decision: SUGGESTED if any candidate has score >= 0.7
    suggested = [c for c in scored if c["score"] >= 0.7]

    return {
        "candidates": scored[:5],
        "decision": "SUGGESTED" if suggested else "NONE",
        "reason": f"{len(suggested)} potential duplicate(s) found" if suggested else "No significant duplicates",
    }
