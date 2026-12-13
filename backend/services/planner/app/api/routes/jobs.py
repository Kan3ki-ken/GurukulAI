from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings
from app.db import get_db
from app.models import PlannerJob
from app.schemas import (
    CreatePlanJobRequest,
    JobAcceptedResponse,
    PlanJobRead,
    PlanJobSummary,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _fallback_title(prompt: str) -> str:
    first_line = next((line.strip() for line in prompt.splitlines() if line.strip()), "")
    return first_line[:80] or "Untitled study plan"


def _job_summary(job: PlannerJob) -> PlanJobSummary:
    result = job.result_json or {}
    syllabus = result.get("syllabus") or {}
    lessons = result.get("lessons") or syllabus.get("lessons") or []
    quiz_set_count = 0
    for lesson in lessons:
        quiz_sets = lesson.get("quiz_sets") if isinstance(lesson, dict) else None
        if isinstance(quiz_sets, list):
            quiz_set_count += len(quiz_sets)
        elif isinstance(lesson, dict):
            quiz_set_count += int(lesson.get("quiz_set_count") or 0)

    return PlanJobSummary(
        id=job.id,
        user_id=job.user_id,
        status=job.status,
        stage=job.stage,
        stage_detail=job.stage_detail,
        title=str(syllabus.get("title") or _fallback_title(job.prompt)),
        prompt=job.prompt,
        materials_json=job.materials_json or [],
        options_json=job.options_json or {},
        lesson_count=len(lessons),
        quiz_set_count=quiz_set_count,
        error=job.error,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        updated_at=job.updated_at,
    )


@router.post("", response_model=JobAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_job(
    payload: CreatePlanJobRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> JobAcceptedResponse:
    settings = get_settings()
    job = PlannerJob(
        user_id=current_user.id,
        status="queued",
        stage="queued",
        prompt=payload.prompt,
        materials_json=[m.model_dump() for m in payload.materials],
        options_json=payload.options.model_dump(),
        max_attempts=settings.worker_max_attempts,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return JobAcceptedResponse(job_id=job.id, status=job.status)


@router.get("/{job_id}", response_model=PlanJobRead)
async def get_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PlannerJob:
    job = await db.get(PlannerJob, job_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


@router.get("", response_model=list[PlanJobSummary])
async def list_jobs(
    db: AsyncSession = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    job_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PlanJobSummary]:
    stmt = select(PlannerJob).where(PlannerJob.user_id == current_user.id)
    if job_status:
        stmt = stmt.where(PlannerJob.status == job_status)
    stmt = stmt.order_by(PlannerJob.created_at.desc()).offset(offset).limit(limit)

    res = await db.execute(stmt)
    return [_job_summary(job) for job in res.scalars().all()]
