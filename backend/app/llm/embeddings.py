"""Gemini embedding adapter.

Uses gemini-embedding-2 with 768 dimensions, cosine similarity.
Mock mode returns deterministic vectors so RAG and duplicate detection can be
tested without calling the Gemini API.
"""

from __future__ import annotations

import hashlib
import math

from app.config.settings import get_settings


class EmbeddingError(RuntimeError):
    """Raised when embedding generation fails, is misconfigured, or returns invalid data."""


class EmbeddingModel:
    """Embedding model adapter with explicit mock mode and strict production validation."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.model_name = self.settings.gemini_embedding_model
        self.dimension = self.settings.embedding_dimension

    async def embed_text(self, text: str) -> list[float]:
        """Return a dimension-validated vector for the given text.

        Mock vectors are returned ONLY when llm_mode == 'mock'.
        In non-mock modes, missing credentials, provider failures, malformed
        responses, or dimension mismatches raise EmbeddingError.
        """
        if self.settings.llm_mode == "mock":
            return self._mock_vector(text)

        api_key = (self.settings.gemini_api_key or "").strip()
        if not api_key:
            raise EmbeddingError(
                "GEMINI_API_KEY is required when llm_mode is not 'mock'"
            )

        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            result = client.models.embed_content(
                model=self.model_name,
                contents=text,
                config={"task_type": "RETRIEVAL_DOCUMENT"},
            )
        except Exception as exc:
            raise EmbeddingError(f"Embedding provider failure: {exc!s}") from exc

        embeddings = getattr(result, "embeddings", None)
        if not embeddings or not hasattr(embeddings[0], "values"):
            raise EmbeddingError("Malformed embedding provider response: missing embeddings")

        raw_values = embeddings[0].values
        if not isinstance(raw_values, (list, tuple)):
            raise EmbeddingError("Malformed embedding provider response: values must be a sequence")

        if len(raw_values) != self.dimension:
            raise EmbeddingError(
                f"Embedding dimension mismatch: expected {self.dimension}, got {len(raw_values)}"
            )

        try:
            vector = [float(v) for v in raw_values]
        except (TypeError, ValueError) as exc:
            raise EmbeddingError("Malformed embedding provider response: non-numeric values") from exc

        if not all(math.isfinite(v) for v in vector):
            raise EmbeddingError("Malformed embedding provider response: non-finite values")

        return vector

    def _mock_vector(self, text: str) -> list[float]:
        import random

        seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)
        rng = random.Random(seed)
        return [rng.uniform(-1, 1) for _ in range(self.dimension)]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts."""
        return [await self.embed_text(t) for t in texts]


# Module-level singleton
_embedding_model: EmbeddingModel | None = None


def get_embedding_model() -> EmbeddingModel:
    """Return the singleton embedding model."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = EmbeddingModel()
    return _embedding_model
