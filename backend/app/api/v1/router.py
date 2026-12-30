"""Top-level API router that includes every v1 route module."""

from __future__ import annotations

from fastapi import APIRouter

api_router = APIRouter()

from app.api.v1 import (
    admin,
    analytics,
    auth,
    catalog,
    escalation,
    evidence,
    grievances,
    incidents,
    intake,
    notifications,
    officers,
    policy,
    recurrence,
    reviews,
    silence,
    tasks,
    work_orders,
)

api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(grievances.router, prefix="/grievances", tags=["grievances"])
api_router.include_router(intake.router, prefix="/intake", tags=["intake"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
api_router.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
api_router.include_router(policy.router, prefix="/policy", tags=["policy"])
api_router.include_router(escalation.router, prefix="/escalation", tags=["escalation"])
api_router.include_router(evidence.router, prefix="/evidence", tags=["evidence"])
api_router.include_router(recurrence.router, prefix="/recurrence", tags=["recurrence"])
api_router.include_router(silence.router, prefix="/silence", tags=["silence"])
api_router.include_router(work_orders.router, prefix="/work-orders", tags=["work-orders"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(catalog.router, tags=["catalog"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(incidents.router, prefix="/incidents", tags=["incidents"])
api_router.include_router(officers.router, prefix="/officers", tags=["officers"])

__all__ = ["api_router"]
