"""Langfuse observability client with PII masking (Langfuse SDK v5+ compatible)."""

from __future__ import annotations

import logging

from app.config.settings import get_settings
from app.observability.pii_masking import mask_dict

logger = logging.getLogger(__name__)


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
        self._root_spans: dict[str, object] = {}

    def _get_client(self):
        if self._client is None and self._enabled:
            try:
                from langfuse import Langfuse

                self._client = Langfuse(
                    public_key=self.settings.langfuse_public_key,
                    secret_key=self.settings.langfuse_secret_key,
                    base_url=self.settings.langfuse_base_url or None,
                )
            except (ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
                logger.warning("Langfuse init disabled: %s", exc)
                self._enabled = False
        return self._client

    def trace(
        self,
        *,
        trace_id: str,
        name: str,
        metadata: dict | None = None,
    ) -> dict:
        """Start or return a trace context. Safe to call when Langfuse is down."""
        if not self._enabled:
            return {"trace_id": trace_id, "enabled": False}
        client = self._get_client()
        if client is None:
            return {"trace_id": trace_id, "enabled": False}
        safe_meta = mask_dict(metadata) if metadata else {}
        try:
            obs = client.start_observation(
                name=name,
                as_type="span",
                metadata={"app_trace_id": trace_id, **safe_meta},
            )
            self._root_spans[trace_id] = obs
            return {
                "trace_id": trace_id,
                "enabled": True,
                "langfuse_trace_id": getattr(obs, "trace_id", None),
                "_obs": obs,
            }
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as exc:  # pragma: no cover - network/SDK failure guard
            logger.warning("Langfuse trace failed: %s", exc)
            return {"trace_id": trace_id, "enabled": False}

    def span(
        self,
        *,
        trace_id: str,
        name: str,
        metadata: dict | None = None,
    ) -> dict:
        """Create a span within a trace."""
        if not self._enabled:
            return {"trace_id": trace_id, "span_name": name, "enabled": False}
        client = self._get_client()
        if client is None:
            return {"trace_id": trace_id, "span_name": name, "enabled": False}
        safe_meta = mask_dict(metadata) if metadata else {}
        parent = self._root_spans.get(trace_id)
        try:
            if parent is not None and hasattr(parent, "start_observation"):
                obs = parent.start_observation(
                    name=name,
                    as_type="span",
                    metadata=safe_meta,
                )
            else:
                obs = client.start_observation(
                    name=name,
                    as_type="span",
                    metadata={"app_trace_id": trace_id, **safe_meta},
                )
            return {
                "trace_id": trace_id,
                "span_name": name,
                "enabled": True,
                "_obs": obs,
            }
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as exc:  # pragma: no cover - network/SDK failure guard
            logger.warning("Langfuse span failed: %s", exc)
            return {"trace_id": trace_id, "span_name": name, "enabled": False}

    def end_observation(
        self,
        span: dict | None,
        *,
        output: dict | None = None,
    ) -> None:
        """Finish a Langfuse observation if active."""
        if not span:
            return
        obs = span.get("_obs")
        if obs is None:
            return
        try:
            if output is not None and hasattr(obs, "update"):
                obs.update(output=mask_dict(output))
            if hasattr(obs, "end"):
                obs.end()
            tid = span.get("trace_id")
            if tid and self._root_spans.get(tid) is obs:
                self._root_spans.pop(tid, None)
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as exc:  # pragma: no cover - network/SDK failure guard
            logger.warning("Langfuse end_observation failed: %s", exc)

    def event(
        self,
        *,
        trace_id: str,
        name: str,
        payload: dict | None = None,
    ) -> None:
        """Record an event in a trace."""
        if not self._enabled:
            return
        client = self._get_client()
        if client is None:
            return
        safe_payload = mask_dict(payload) if payload else {}
        parent = self._root_spans.get(trace_id)
        try:
            if parent is not None and hasattr(parent, "create_event"):
                parent.create_event(
                    name=name,
                    metadata=safe_payload,
                )
            elif hasattr(client, "create_event"):
                client.create_event(
                    name=name,
                    metadata={"app_trace_id": trace_id, **safe_payload},
                )
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as exc:  # pragma: no cover - network/SDK failure guard
            logger.warning("Langfuse event failed: %s", exc)

    def flush(self) -> None:
        """Flush pending traces to Langfuse."""
        if not self._enabled or self._client is None:
            return
        try:
            for tid, obs in list(self._root_spans.items()):
                if hasattr(obs, "end"):
                    obs.end()
                self._root_spans.pop(tid, None)
            if hasattr(self._client, "flush"):
                self._client.flush()
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as exc:  # pragma: no cover - network/SDK failure guard
            logger.warning("Langfuse flush failed: %s", exc)


# Module-level singleton
_langfuse: LangfuseClient | None = None


def get_langfuse() -> LangfuseClient:
    """Return the singleton Langfuse client."""
    global _langfuse
    if _langfuse is None:
        _langfuse = LangfuseClient()
    return _langfuse
