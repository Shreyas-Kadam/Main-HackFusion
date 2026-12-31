"""Walking skeleton test: graph runner returns valid output for a submission.

Tests the Phase 1 Gate 1 critical path: submission → graph → policy decision.
No real database required — uses mock LLM provider.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.graph.runner import run_grievance_workflow


@pytest.mark.asyncio
async def test_graph_submission_returns_policy_decision():
    """A grievance submission through the graph returns a valid policy route."""
    graph_input = {
        "grievance_id": str(uuid.uuid4()),
        "citizen_id": str(uuid.uuid4()),
        "original_text": "Pothole on Main Street near bus stop",
        "original_language": "en",
        "normalized_text_en": "Pothole on Main Street near bus stop",
        "category_id": "C001",
        "location": {"taluka": "Nanded", "locality": "Main Street"},
        "sensitive": False,
        "keyword_sensitive": False,
        "model_sensitive_signal": False,
        "llm_calls_used": 1,
        "identity_hiding": False,
        "policy_route": "",
        "embedding_ref": None,
        "retrieved_cases": [],
        "duplicate_candidates": [],
        "priority_result": {},
        "sla_result": {},
        "human_review_id": None,
        "action_results": [],
        "warnings": [],
        "trace_id": None,
        "policy_version": "V1",
        "missing_answers": [],
        "injection_flags": [],
        "sentiment": None,
        "ai_summary": None,
    }

    output = await run_grievance_workflow(graph_input)

    assert output["grievance_id"] == graph_input["grievance_id"]
    assert output["policy_route"] in ("AUTO_ASSIGN", "HUMAN_REVIEW", "SENSITIVE_REVIEW")
    assert "action_results" in output
    assert "warnings" in output
    assert "human_review_required" in output


@pytest.mark.asyncio
async def test_graph_sensitive_case_routes_to_review():
    """A sensitive grievance routes to HUMAN_REVIEW or SENSITIVE_REVIEW, never auto-closes."""
    graph_input = {
        "grievance_id": str(uuid.uuid4()),
        "citizen_id": str(uuid.uuid4()),
        "original_text": "Domestic violence complaint",
        "original_language": "en",
        "normalized_text_en": "Domestic violence complaint",
        "category_id": "C006",
        "location": {"taluka": "Nanded", "locality": "Main Street"},
        "sensitive": True,
        "keyword_sensitive": True,
        "model_sensitive_signal": False,
        "llm_calls_used": 1,
        "identity_hiding": False,
        "policy_route": "",
        "embedding_ref": None,
        "retrieved_cases": [],
        "duplicate_candidates": [],
        "priority_result": {},
        "sla_result": {},
        "human_review_id": None,
        "action_results": [],
        "warnings": [],
        "trace_id": None,
        "policy_version": "V1",
        "missing_answers": [],
        "injection_flags": [],
        "sentiment": None,
        "ai_summary": None,
    }

    output = await run_grievance_workflow(graph_input)

    assert output["policy_route"] in ("SENSITIVE_REVIEW", "HUMAN_REVIEW")
    assert output["human_review_required"] is True


if __name__ == "__main__":
    asyncio.run(test_graph_submission_returns_policy_decision())
    asyncio.run(test_graph_sensitive_case_routes_to_review())
    print("All walking skeleton tests passed!")
