from __future__ import annotations

from typing import Any

from app.services import attempts, planner_client, progress
from app.services.planner_mapper import summary_fields


async def dashboard_summary(user_id: int, authorization: str) -> dict[str, Any]:
    jobs = await planner_client.list_jobs(authorization, limit=20)
    summaries = [summary_fields(job) for job in jobs]

    active_job = next(
        (
            summary
            for summary in summaries
            if summary["status"] in {"queued", "processing"}
        ),
        None,
    )

    continue_learning = await progress.latest_in_progress(user_id)
    attempt_stats = await attempts.stats(user_id)
    progress_stats = await progress.stats(user_id)

    return {
        "active_job": active_job,
        "continue_learning": continue_learning,
        "recent_jobs": summaries[:8],
        "stats": {
            "lessons_completed": progress_stats["lessons_completed"],
            "quizzes_taken": attempt_stats["quizzes_taken"],
            "average_score": attempt_stats["average_score"],
            "minutes_learned": progress_stats["minutes_learned"],
            "streak_days": progress.streak_days(
                progress_stats["activity_dates"], attempt_stats["activity_dates"]
            ),
        },
    }
