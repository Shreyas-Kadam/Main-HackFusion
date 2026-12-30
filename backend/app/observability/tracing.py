"""Distributed tracing helpers for the grievance workflow.

Correlates Langfuse traces with AI execution records and audit logs.
"""

from __future__ import annotations

from app.observability.langfuse_client import get_langfuse


def start_trace(
    *,
    trace_id: str,
    grievance_id: str | None = None,
    name: str = "grievance_workflow",
) -> dict:
    """Start a Langfuse trace for a grievance-processing run."""
    lf = get_langfuse()
    return lf.trace(trace_id=trace_id, name=name, metadata={"grievance_id": grievance_id})


def start_span(
    *,
    trace_id: str,
    node_name: str,
    agent_name: str,
) -> dict:
    """Start a span for a graph node."""
    lf = get_langfuse()
    return lf.span(
        trace_id=trace_id,
        name=f"{agent_name}:{node_name}",
        metadata={"node": node_name, "agent": agent_name},
    )


def end_span(
    *,
    trace_id: str,
    span: dict,
    status: str = "completed",
    latency_ms: int | None = None,
) -> None:
    """End a span and record its outcome safely."""
    obs = span.get("_observation") if isinstance(span, dict) else None
    if obs is None:
        return
    try:
        meta: dict = {"status": status}
        if latency_ms is not None:
            meta["latency_ms"] = latency_ms
        if hasattr(obs, "update"):
            obs.update(metadata=meta)
        if hasattr(obs, "end"):
            obs.end()
    except Exception:  # noqa: BLE001
        return
