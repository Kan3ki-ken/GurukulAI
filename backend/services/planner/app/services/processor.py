from __future__ import annotations

from typing import Any

from app.models import PlannerJob
from app.services.agent import PlannerAgent


async def process_job(job: PlannerJob, progress_cb=None) -> dict[str, Any]:
    agent = PlannerAgent()
    return await agent.run(job, progress_cb=progress_cb)
