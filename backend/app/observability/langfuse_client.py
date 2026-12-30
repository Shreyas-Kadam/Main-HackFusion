"""Langfuse observability client with PII masking (Langfuse v5 SDK)."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.config.settings import get_settings
from app.observability.pii_masking import mask_dict

_HEX32_RE = re.compile(r"^[0-9a-f]{32}$")


def _normalize_trace_id(trace_id: str) -> str:
    """Return a 32-char lowercase hex trace ID required by Langfuse v5 TraceContext."""
    cleaned = trace_id.replace("-", "").strip().lower()
    if _HEX32_RE.match(cleaned):
        return cleaned
    return hashlib.sha256(trace_id.encode("utf-8")).hexdigest()[:32]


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

    @property
    def enabled(self) -> bool:
        """Return True only when Langfuse credentials are configured and active."""
        return self._enabled

    def _get_client(self):
        if self._client is None and self._enabled:
            try:
                from langfuse import Langfuse

                self._client = Langfuse(
                    public_key=self.settings.langfuse_public_key,
                    secret_key=self.settings.langfuse_secret_key,
                    base_url=self.settings.langfuse_base_url or None,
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
        """Start a root observation for a trace. Safe to call when Langfuse is down."""
        if not self._enabled:
            return {"trace_id": trace_id, "enabled": False}
        client = self._get_client()
        if client is None:
            return {"trace_id": trace_id, "enabled": False}
        safe_meta = mask_dict(metadata) if metadata else {}
        try:
            obs = client.start_observation(
                trace_context={"trace_id": _normalize_trace_id(trace_id)},
                name=name,
                as_type="span",
                metadata=safe_meta,
            )
            return {"trace_id": trace_id, "enabled": True, "_observation": obs}
        except Exception:  # noqa: BLE001
            self._enabled = False
            return {"trace_id": trace_id, "enabled": False}

    def span(
        self,
        *,
        trace_id: str,
        name: str,
        metadata: dict | None = None,
    ) -> dict:
        """Create a span observation within a trace."""
        if not self._enabled:
            return {"trace_id": trace_id, "span_name": name, "enabled": False}
        client = self._get_client()
        if client is None:
            return {"trace_id": trace_id, "span_name": name, "enabled": False}
        safe_meta = mask_dict(metadata) if metadata else {}
        try:
            obs = client.start_observation(
                trace_context={"trace_id": _normalize_trace_id(trace_id)},
                name=name,
                as_type="span",
                metadata=safe_meta,
            )
            return {"trace_id": trace_id, "span_name": name, "enabled": True, "_observation": obs}
        except Exception:  # noqa: BLE001
            self._enabled = False
            return {"trace_id": trace_id, "span_name": name, "enabled": False}

    def event(
        self,
        *,
        trace_id: str,
        name: str,
        payload: dict | None = None,
    ) -> bool:
        """Record an event in a trace. Returns True only if actually recorded."""
        if not self._enabled:
            return False
        client = self._get_client()
        if client is None:
            return False
        safe_payload = mask_dict(payload) if payload else {}
        try:
            client.create_event(
                trace_context={"trace_id": _normalize_trace_id(trace_id)},
                name=name,
                metadata=safe_payload,
            )
        except Exception:  # noqa: BLE001
            self._enabled = False
            return False
        else:
            return True

    def record_llm_call(
        self,
        *,
        trace_id: str | None = None,
        provider: str,
        model: str,
        duration_ms: int,
        retry_count: int,
        cache_hit: bool,
        fallback_used: bool,
        status: str,
        usage: dict[str, int] | None = None,
        error_type: str | None = None,
    ) -> dict[str, Any]:
        """Record non-sensitive LLM gateway lifecycle metadata via Langfuse generation."""
        metadata: dict[str, Any] = {
            "provider": provider,
            "model": model,
            "duration_ms": duration_ms,
            "retry_count": retry_count,
            "cache_hit": cache_hit,
            "fallback_used": fallback_used,
            "status": status,
        }
        if usage is not None:
            metadata["usage"] = dict(usage)
        if error_type is not None:
            metadata["error_type"] = error_type

        recorded = False
        if self._enabled:
            client = self._get_client()
            if client is not None:
                safe_meta = mask_dict(metadata)
                trace_ctx = (
                    {"trace_id": _normalize_trace_id(trace_id)} if trace_id else None
                )
                level = (
                    "ERROR"
                    if status == "error"
                    else ("WARNING" if fallback_used else "DEFAULT")
                )
                try:
                    obs = client.start_observation(
                        trace_context=trace_ctx,
                        name="llm_gateway.chat",
                        as_type="generation",
                        model=model,
                        metadata=safe_meta,
                        usage_details=dict(usage) if usage else None,
                        level=level,
                        status_message=error_type,
                    )
                    obs.end()
                    recorded = True
                except Exception:  # noqa: BLE001
                    self._enabled = False
                    recorded = False

        return {
            "recorded": recorded,
            "enabled": self._enabled,
            "trace_id": trace_id,
            "metadata": metadata,
        }

    def flush(self) -> None:
        """Flush pending traces to Langfuse."""
        if not self._enabled or self._client is None:
            return
        try:
            self._client.flush()
        except Exception:  # noqa: BLE001
            self._enabled = False


# Module-level singleton
_langfuse: LangfuseClient | None = None


def get_langfuse() -> LangfuseClient:
    """Return the singleton Langfuse client."""
    global _langfuse
    if _langfuse is None:
        _langfuse = LangfuseClient()
    return _langfuse
