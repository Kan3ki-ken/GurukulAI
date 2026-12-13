from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db.mongo import get_mongo_db

COLLECTION = "lesson_progress"

VALID_STATUS = {"not_started", "in_progress", "completed"}


def serialize(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "job_id": str(doc.get("job_id") or ""),
        "lesson_order": int(doc.get("lesson_order") or 0),
        "status": str(doc.get("status") or "not_started"),
        "time_spent_seconds": int(doc.get("time_spent_seconds") or 0),
        "position_seconds": int(doc.get("position_seconds") or 0),
        "updated_at": doc.get("updated_at") or datetime.now(timezone.utc),
    }


async def update_progress(
    user_id: int,
    *,
    job_id: str,
    lesson_order: int,
    status: str,
    time_spent_seconds: int = 0,
    position_seconds: int = 0,
) -> dict[str, Any]:
    if status not in VALID_STATUS:
        raise ValueError("Invalid lesson status")
    if lesson_order < 1:
        raise ValueError("Lesson order must be positive")

    now = datetime.now(timezone.utc)
    db = get_mongo_db()
    await db[COLLECTION].update_one(
        {"user_id": user_id, "job_id": job_id, "lesson_order": lesson_order},
        {
            "$setOnInsert": {
                "user_id": user_id,
                "job_id": job_id,
                "lesson_order": lesson_order,
                "created_at": now,
            },
            "$set": {
                "status": status,
                "time_spent_seconds": max(0, int(time_spent_seconds)),
                "position_seconds": max(0, int(position_seconds)),
                "updated_at": now,
            },
        },
        upsert=True,
    )
    doc = await db[COLLECTION].find_one(
        {"user_id": user_id, "job_id": job_id, "lesson_order": lesson_order}
    )
    if doc is None:
        raise ValueError("Failed to save lesson progress")
    return serialize(doc)


async def progress_for_job(user_id: int, job_id: str) -> dict[int, dict[str, Any]]:
    db = get_mongo_db()
    cursor = db[COLLECTION].find({"user_id": user_id, "job_id": job_id})
    return {
        int(doc.get("lesson_order") or 0): serialize(doc) async for doc in cursor
    }


async def latest_in_progress(user_id: int) -> dict[str, Any] | None:
    db = get_mongo_db()
    doc = await db[COLLECTION].find_one(
        {"user_id": user_id, "status": "in_progress"},
        sort=[("updated_at", -1)],
    )
    return serialize(doc) if doc else None


async def lesson_statuses(user_id: int) -> dict[tuple[str, int], str]:
    db = get_mongo_db()
    cursor = db[COLLECTION].find({"user_id": user_id}, {"job_id": 1, "lesson_order": 1, "status": 1})
    result: dict[tuple[str, int], str] = {}
    async for doc in cursor:
        result[(str(doc.get("job_id")), int(doc.get("lesson_order") or 0))] = str(
            doc.get("status") or "not_started"
        )
    return result


async def stats(user_id: int) -> dict[str, Any]:
    db = get_mongo_db()
    collection = db[COLLECTION]
    lessons_completed = await collection.count_documents(
        {"user_id": user_id, "status": "completed"}
    )

    total_cursor = collection.aggregate(
        [
            {"$match": {"user_id": user_id}},
            {"$group": {"_id": None, "seconds": {"$sum": "$time_spent_seconds"}}},
        ]
    )
    total_seconds = 0
    async for row in total_cursor:
        total_seconds = int(row.get("seconds") or 0)

    activity_dates: list[datetime] = []
    date_cursor = collection.find(
        {"user_id": user_id}, {"updated_at": 1}
    ).sort("updated_at", -1).limit(400)
    async for doc in date_cursor:
        updated = doc.get("updated_at")
        if isinstance(updated, datetime):
            activity_dates.append(updated)

    return {
        "lessons_completed": lessons_completed,
        "minutes_learned": total_seconds // 60,
        "activity_dates": activity_dates,
    }


def streak_days(*date_groups: list[datetime]) -> int:
    """Longest current streak ending today or yesterday, using local dates."""
    days = sorted(
        {
            item.astimezone(timezone.utc).date()
            for group in date_groups
            for item in group
            if isinstance(item, datetime)
        },
        reverse=True,
    )
    if not days:
        return 0

    today = datetime.now(timezone.utc).date()
    if days[0] not in {today, today - timedelta(days=1)}:
        return 0

    streak = 1
    for previous, current in zip(days, days[1:]):
        if previous - current == timedelta(days=1):
            streak += 1
        else:
            break
    return streak
