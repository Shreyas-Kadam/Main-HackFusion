"""E2E Scenario 1 — Routine complaint (Blueprint section 19.7).

Flow:
  Citizen submits → prescreen clears → intake extracts → policy gate
  permits AUTO_ASSIGN → SLA computed → action tools execute → officer
  sees assignment → citizen receives tracking.

Asserts:
  - Grievance gets a tracking number / workflow state
  - Policy route is AUTO_ASSIGN (not sensitive)
  - Action results include assignment
  - SLA due date is set
  - No PII in trace
"""

import pytest
from tests.e2e.helpers import make_graph_input, run_full_workflow, assert_no_pii_in_trace


@pytest.mark.asyncio
async def test_routine_complaint_full_path():
    grievance_input = make_graph_input(
        grievance_id="gr-routine-001",
        citizen_id="citizen-routine-001",
        text="Pothole on Main Street near the market, needs repair.",
        category_id="ROAD001",
        taluka="Nanded",
    )

    output = await run_full_workflow(grievance_input)

    # Workflow persists
    assert output["grievance_id"] == "gr-routine-001"
    assert output["workflow_state"] == "SUBMITTED"

    # Policy gate: routine, not sensitive → AUTO_ASSIGN
    assert output["policy_route"] == "AUTO_ASSIGN"
    assert output["sensitive"] is False

    # SLA computed
    assert output["sla_result"]["sla_days"] == 5
    assert output["sla_result"]["due_at"] is not None
    assert output["priority_result"]["risk_band"] in ("LOW", "MEDIUM", "HIGH", "BREACHED")

    # Action tools executed (assignment allowed)
    assert len(output["action_results"]) > 0
    assert any(a["success"] for a in output["action_results"])

    # Trace exists and has no PII
    assert output["trace_id"] is not None
    assert_no_pii_in_trace(output["trace_id"])
