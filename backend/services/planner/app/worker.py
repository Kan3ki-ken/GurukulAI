import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.db import AsyncSessionLocal
from app.models import PlannerJob
from app.services.processor import process_job

logger = logging.getLogger(__name__)


async def _claim_next_job() -> PlannerJob | None:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            stmt = (
                select(PlannerJob)
                .where(PlannerJob.status == "queued")
                .order_by(PlannerJob.created_at.asc())
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            result = await session.execute(stmt)
            job = result.scalar_one_or_none()
            if job is None:
                return None
            job.status = "processing"
            job.stage = "starting"
            job.stage_detail = "Preparing the planner worker"
            job.started_at = datetime.now(timezone.utc)
            job.attempts += 1
            job.error = None
            # return detached data by refreshing before session closes
            await session.flush()
            job_id = job.id
        # load fresh instance
    async with AsyncSessionLocal() as session:
        return await session.get(PlannerJob, job_id)


async def _mark_job(
    job_id,
    *,
    status: str,
    stage: str,
    stage_detail: str | None = None,
    result: dict | None = None,
    error: str | None = None,
):
    async with AsyncSessionLocal() as session:
        async with session.begin():
            job = await session.get(PlannerJob, job_id)
            if not job:
                return
            job.status = status
            job.stage = stage
            job.stage_detail = stage_detail
            if result is not None:
                job.result_json = result
            job.error = error
            if status in {"completed", "failed"}:
                job.finished_at = datetime.now(timezone.utc)


async def _run_one(job: PlannerJob) -> None:
    settings = get_settings()

    async def progress(stage: str, detail: str = ""):
        logger.info("Planner job %s stage=%s %s", job.id, stage, detail)
        await _mark_job(
            job.id,
            status="processing",
            stage=stage,
            stage_detail=detail or None,
        )

    try:
        await progress("loading_materials", "Loading uploaded study materials")
        result = await process_job(job, progress_cb=progress)
        await _mark_job(
            job.id,
            status="completed",
            stage="done",
            stage_detail="Your study plan is ready",
            result=result,
        )
        logger.info("Planner job %s completed", job.id)
    except Exception as exc:
        logger.exception("Planner job %s failed: %s", job.id, exc)
        # retry by requeueing if attempts remain
        async with AsyncSessionLocal() as session:
            async with session.begin():
                fresh = await session.get(PlannerJob, job.id)
                if not fresh:
                    return
                fresh.error = str(exc)
                fresh.finished_at = datetime.now(timezone.utc)
                if fresh.attempts < max(fresh.max_attempts, settings.worker_max_attempts):
                    fresh.status = "queued"
                    fresh.stage = "queued_retry"
                    fresh.stage_detail = f"Retrying after error: {str(exc)[:180]}"
                    fresh.finished_at = None
                else:
                    fresh.status = "failed"
                    fresh.stage = "failed"
                    fresh.stage_detail = str(exc)[:500]


async def worker_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    poll = max(0.2, float(settings.worker_poll_interval_seconds))
    logger.info("Planner worker started (poll=%ss)", poll)
    while not stop_event.is_set():
        job = await _claim_next_job()
        if job is None:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=poll)
            except asyncio.TimeoutError:
                pass
            continue
        await _run_one(job)
    logger.info("Planner worker stopped")
