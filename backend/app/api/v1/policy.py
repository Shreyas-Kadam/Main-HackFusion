"""Policy API routes — Extension 1 slice file.

Blueprint section 15.1 slice files: Shubham writes `policy.py` in api/v1/,
schemas/, models/, repositories/. Akash adds the router registration and
migration for each.

Endpoints:
  POST   /api/v1/policy/validate   - Validate without applying
  POST   /api/v1/policy/activate   - Validate and activate
  GET    /api/v1/policy/versions   - Version log

Owned by Shubham. Akash wires `router` into `app/api/v1/router.py`.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List

from app.schemas.policy import (
    PolicyActivateRequest,
    PolicyActivateResponse,
    PolicyValidationErrorSchema,
    PolicyVersionSchema,
    PolicyDecisionSchema,
    PolicyCheckAnswersRequest,
    PolicyCheckAnswersResponse,
)
from app.policy.activation import policy_manager, PolicyFileContent
from app.policy.parser import parse_policy_files, check_answers
from app.policy.rules import effective, PolicyDecision
from app.policy.authorize import Actor, authorize, AuthorizationError

router = APIRouter(prefix="/policy", tags=["policy"])


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------

def get_actor() -> Actor:
    """Stub dependency: in real impl, extracts actor from JWT + DB profile.

    Akash owns auth deps. This stub returns a default admin actor so the
    route can be built and tested before Akash's auth layer lands.
    """
    return Actor(user_id="system", role="admin")


# ---------------------------------------------------------------------------
# POST /policy/validate
# ---------------------------------------------------------------------------

@router.post("/validate", response_model=List[PolicyValidationErrorSchema])
async def validate_policy(
    request: PolicyActivateRequest,
    actor: Actor = Depends(get_actor),
) -> List[PolicyValidationErrorSchema]:
    """Validate a policy update without applying it (Extension 1).

    Any error returns file/line/reason and leaves previous version active.
    """
    files = {f.name: f.content for f in request.files}
    errors = policy_manager.validate_files(files, request.version)
    return [
        PolicyValidationErrorSchema(file=e.file, line=e.line, reason=e.reason)
        for e in errors
    ]


# ---------------------------------------------------------------------------
# POST /policy/activate
# ---------------------------------------------------------------------------

@router.post("/activate", response_model=PolicyActivateResponse)
async def activate_policy(
    request: PolicyActivateRequest,
    actor: Actor = Depends(get_actor),
) -> PolicyActivateResponse:
    """Validate and activate a policy version (Extension 1).

    Single transaction. Rejection names file/line/reason. Idempotent re-activation
    returns already_active with no work order.
    """
    files = {f.name: f.content for f in request.files}
    result = policy_manager.activate_policy_version(
        version=request.version,
        files=files,
        activated_by=actor.user_id,
    )
    return PolicyActivateResponse(
        version=result.version,
        activated=result.activated,
        already_active=result.already_active,
        rejected=result.rejected,
        errors=[
            PolicyValidationErrorSchema(file=e.file, line=e.line, reason=e.reason)
            for e in result.errors
        ],
        re_evaluated_cases=result.re_evaluated_cases,
        work_orders_created=result.work_orders_created,
        stopped_work_orders=result.stopped_work_orders,
        activated_at=result.activated_at,
    )


# ---------------------------------------------------------------------------
# GET /policy/versions
# ---------------------------------------------------------------------------

@router.get("/versions", response_model=List[PolicyVersionSchema])
async def list_policy_versions(
    actor: Actor = Depends(get_actor),
) -> List[PolicyVersionSchema]:
    """Version log — all policy versions and their status (Extension 1)."""
    records = policy_manager.list_versions()
    return [
        PolicyVersionSchema(
            version=r.version,
            hash=r.hash,
            status=r.status,
            activated_at=r.activated_at,
            activated_by=r.activated_by,
            error_summary=r.error_summary,
            cases_count=r.cases_count,
        )
        for r in records
    ]


# ---------------------------------------------------------------------------
# POST /policy/effective (compute effective policy for a grievance)
# ---------------------------------------------------------------------------

@router.post("/effective", response_model=PolicyDecisionSchema)
async def compute_effective_policy(
    category_id: str,
    taluka: str,
    policy_version: Optional[str] = None,
    actor: Actor = Depends(get_actor),
) -> PolicyDecisionSchema:
    """Compute the effective policy decision for a category/taluka.

    Used by the policy gate node and officer UI to show department, SLA,
    sensitivity, and allowed actions.
    """
    decision: PolicyDecision = effective(category_id, taluka, policy_version)
    return PolicyDecisionSchema(
        category_id=decision.category_id,
        taluka=decision.taluka,
        department_id=decision.department_id,
        department_name=decision.department_name,
        sla_days=decision.sla_days,
        sensitive=decision.sensitive,
        identity_hiding=decision.identity_hiding,
        review_required=decision.review_required,
        auto_resolution_allowed=decision.auto_resolution_allowed,
        allowed_actions=decision.allowed_actions,
        route=decision.route,
        policy_version=decision.policy_version,
        local_rule_applied=decision.local_rule_applied,
        local_rule_id=decision.local_rule_id,
        reasons=decision.reasons,
    )


# ---------------------------------------------------------------------------
# POST /policy/check-answers
# ---------------------------------------------------------------------------

@router.post("/check-answers", response_model=PolicyCheckAnswersResponse)
async def check_policy_answers(
    request: PolicyCheckAnswersRequest,
    actor: Actor = Depends(get_actor),
) -> PolicyCheckAnswersResponse:
    """Check citizen-provided answers against required policy fields.

    Returns (missing, invalid) lists. Used when a local rule requires
    follow-up answers from the citizen.
    """
    missing, invalid = check_answers(
        category_id=request.category_id,
        answers=request.answers,
        policy_version=request.policy_version,
    )
    return PolicyCheckAnswersResponse(missing=missing, invalid=invalid)
