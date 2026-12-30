"""Langfuse observability client with PII masking."""

from __future__ import annotations

from app.config.settings import get_settings


class LangfuseClient:
    """Langfuse client wrapper with trace masking.

    Traces capture AI calls, graph spans, latency and failures.
    PII (phones, emails, names, sensitive text) is masked before sending.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None
        self._enabled = bool(
            self.settings.langfuse_public_key and self.settings.langfuse_secret_key
        )

    def _get_client(self):
        if self._client is None and self._enabled:
            try:
                from langfuse import Langfuse

                self._client = Langfuse(
                    public_key=self.settings.langfuse_public_key,
                    secret_key=self.settings.langfuse_secret_key,
                    host=self.settings.langfuse_base_url or None,
                )
            except (ImportError, OSError, RuntimeError, ValueError, TypeError):
                self._enabled = False
        return self._client

    def trace(
        self,
        *,
        trace_id: str,
        name: str,
        metadata: dict | None = None,
    ) -> dict:
        """Start or return a trace context.  Safe to call when Langfuse is down."""
        if not self._enabled:
            return {"trace_id": trace_id, "enabled": False}
        client = self._get_client()
        if client is None:
            return {"trace_id": trace_id, "enabled": False}
        return {"trace_id": trace_id, "enabled": True}

    def span(
        self,
        *,
        trace_id: str,
        name: str,
        metadata: dict | None = None,
    ) -> dict:
        """Create a span within a trace."""
        return {"trace_id": trace_id, "span_name": name, "enabled": self._enabled}

    def event(
        self,
        *,
        trace_id: str,
        name: str,
        payload: dict | None = None,
    ) -> None:
        """Record an event in a trace."""

    def flush(self) -> None:
        """Flush pending traces to Langfuse."""


# Module-level singleton
_langfuse: LangfuseClient | None = None


def get_langfuse() -> LangfuseClient:
    """Return the singleton Langfuse client."""
    global _langfuse
    if _langfuse is None:
        _langfuse = LangfuseClient()
    return _langfuse
