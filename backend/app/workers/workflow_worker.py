"""Workflow worker: durable background job processing for LangGraph."""

from __future__ import annotations

from app.core.clock import async_now
from app.database.session import get_db_session


async def process_workflow_job(*, job_id: str) -> dict:
    """Process a pending workflow job from the workflow_jobs table."""
    async for session in get_db_session():
        from sqlalchemy import select
        from app.models.grievance import WorkflowJob

        result = await session.execute(select(WorkflowJob).where(WorkflowJob.id == job_id))
        job = result.scalar_one_or_none()
        if job is None:
            return {"status": "not_found"}
        job.status = "PROCESSING"
        job.started_at = await async_now()
        await session.commit()
        return {"status": "processing", "job_id": job_id}


async def enqueue_workflow(*, grievance_id: str, thread_id: str) -> str:
    """Enqueue a new workflow job."""
    async for session in get_db_session():
        from sqlalchemy import select
        from app.models.grievance import WorkflowJob

        job = WorkflowJob(grievance_id=grievance_id, thread_id=thread_id, status="QUEUED")
        session.add(job)
        await session.commit()
        await session.refresh(job)
        return str(job.id)
