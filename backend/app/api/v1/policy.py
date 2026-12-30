"""Policy API routes (Extension 1): Live policy and schema changes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, require_role
from app.core.idempotency import idempotent
from app.models.grievance import PolicyVersion
from app.models.user import Profile
from app.policy.activation import (
    activate_policy_update,
    parse_policy_files,
    validate_policy_update,
)
from app.policy.authorize import authorize
from app.schemas.common import envelope

router = APIRouter(tags=["policy"])


@router.get("/versions")
async def list_policy_versions(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List policy version history."""
    result = await db.execute(
        select(PolicyVersion).order_by(desc(PolicyVersion.created_at))
    )
    versions = result.scalars().all()
    return envelope(
        data={
            "items": [
                {
                    "version_id": str(v.id),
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
    try:
        await authorize(
            actor_type="admin",
            actor_id=str(profile.id),
            action="validate_policy",
            db=db,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    files = body.get("files")
    if not isinstance(files, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="files must be a mapping of filename to CSV content",
        )

    parsed = await parse_policy_files(files)
    valid, errors = await validate_policy_update(parsed, db=db)
    return envelope(
        data={
            "valid": valid,
            "errors": errors,
            "content_hash": parsed.get("content_hash", ""),
        },
    )


@router.post("/activate")
async def activate_policy(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Validate and atomically activate a policy update (Extension 1)."""
    try:
        await authorize(
            actor_type="admin",
            actor_id=str(profile.id),
            action="activate_policy",
            db=db,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    files = body.get("files")
    if not isinstance(files, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="files must be a mapping of filename to CSV content",
        )

    parsed = await parse_policy_files(files)
    content_hash = body.get("content_hash") or parsed.get("content_hash") or f"policy-{len(files)}"

    async def _activate() -> dict:
        return await activate_policy_update(parsed, actor_id=str(profile.id), db=db)

    result = await idempotent(
        scope="policy:activate",
        key=str(content_hash),
        run=_activate,
    )
    return envelope(data=result)
