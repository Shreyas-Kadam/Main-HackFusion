"""Gemini embedding adapter.

Uses gemini-embedding-2 with 768 dimensions, cosine similarity.
Mock mode returns deterministic vectors so RAG and duplicate detection can be
tested without calling the Gemini API.
"""

from __future__ import annotations

import hashlib

from app.config.settings import get_settings


class EmbeddingModel:
    """Embedding model adapter with mock fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.model_name = self.settings.gemini_embedding_model
        self.dimension = self.settings.embedding_dimension

    async def embed_text(self, text: str) -> list[float]:
        """Return a 768-dimensional vector for the given text.

        In mock mode, returns a deterministic pseudo-random vector derived
        from the text hash so that identical inputs produce identical vectors.
        """
        if self.settings.llm_mode == "mock":
            return self._mock_vector(text)

        try:
            from google import genai

            client = genai.Client(api_key=self.settings.gemini_api_key)
            result = client.models.embed_content(
                model=self.model_name,
                contents=text,
                config={"task_type": "RETRIEVAL_DOCUMENT"},
            )
            return result.embeddings[0].values
        except (ImportError, OSError, RuntimeError, ValueError, TypeError, AttributeError):
            return self._mock_vector(text)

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
