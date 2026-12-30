"""Policy API routes (Extension 1 - Shubham): Live policy and schema changes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, require_role
from app.core.idempotency import idempotent
from app.models.user import Profile
from app.policy.activation import (
    activate_policy_update,
    parse_policy_files,
    validate_policy_update,
)
from app.schemas.common import envelope

router = APIRouter(tags=["policy"])


@router.get("/versions")
async def list_policy_versions(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List policy version history."""
    from sqlalchemy import desc, select

    from app.models.grievance import PolicyVersion

    result = await db.execute(
        select(PolicyVersion).order_by(desc(PolicyVersion.created_at))
    )
    versions = result.scalars().all()
    return envelope(
        data={
            "items": [
                {
                    "version_label": v.version_label,
                    "status": v.status,
                    "activated_at": v.activated_at.isoformat() if v.activated_at else None,
                    "content_hash": v.content_hash,
                }
                for v in versions
            ],
        },
    )


@router.post("/validate")
async def validate_policy(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Validate a policy update without applying it."""
    files = body.get("files", {})
    parsed = await parse_policy_files(files)
    valid, errors = await validate_policy_update(parsed)
    return envelope(
        data={
            "valid": valid,
            "errors": errors,
        },
    )


@router.post("/activate")
async def activate_policy(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Validate and activate a policy update (Extension 1)."""
    files = body.get("files", {})
    content_hash = body.get("content_hash", "")

    async def _activate() -> dict:
        parsed = await parse_policy_files(files)
        valid, errors = await validate_policy_update(parsed)
        if not valid:
            return {"activated": False, "errors": errors, "reason": "validation_failed"}

        result = await activate_policy_update(parsed, actor_id=str(profile.id))
        return result

    result = await idempotent(
        scope="policy:activate",
        key=content_hash or f"policy-{len(files)}",
        run=_activate,
    )
    return envelope(data=result)
