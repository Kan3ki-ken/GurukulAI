from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

from app.db.mongo import get_mongo_db

COLLECTION = "quiz_attempts"


def _identifier(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise ValueError("Invalid quiz attempt id") from exc


def serialize(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc.get("_id")),
        "job_id": str(doc.get("job_id") or ""),
        "lesson_order": int(doc.get("lesson_order") or 0),
        "set_number": int(doc.get("set_number") or 0),
        "score": int(doc.get("score") or 0),
        "total": int(doc.get("total") or 0),
        "answers": [int(answer) for answer in (doc.get("answers") or [])],
        "results": doc.get("results") or [],
        "created_at": doc.get("created_at") or datetime.now(timezone.utc),
    }


def _find_quiz_set(job: dict[str, Any], lesson_order: int, set_number: int) -> tuple[dict, dict]:
    result = job.get("result_json") or {}
    syllabus = result.get("syllabus") or {}
    lessons = result.get("lessons") or syllabus.get("lessons") or []

    lesson = next(
        (item for item in lessons if int(item.get("order") or 0) == lesson_order),
        None,
    )
    if lesson is None:
        raise ValueError(f"Lesson {lesson_order} was not found in this study plan")

    quiz_sets = lesson.get("quiz_sets") or []
    quiz_set = next(
        (item for item in quiz_sets if int(item.get("set_number") or 0) == set_number),
        None,
    )
    if quiz_set is None:
        raise ValueError(f"Quiz set {set_number} was not found for lesson {lesson_order}")
    return lesson, quiz_set


def grade(job: dict[str, Any], lesson_order: int, set_number: int, answers: list[int]) -> tuple[list[dict], int, int]:
    _lesson, quiz_set = _find_quiz_set(job, lesson_order, set_number)
    questions = quiz_set.get("questions") or []
    if not questions:
        raise ValueError("This quiz set has no questions yet")
    if len(answers) != len(questions):
        raise ValueError(
            f"Expected {len(questions)} answers but received {len(answers)}"
        )

    results: list[dict[str, Any]] = []
    score = 0
    for index, (question, selected) in enumerate(zip(questions, answers)):
        option_count = len(question.get("options") or [])
        if selected < 0 or selected >= option_count:
            raise ValueError(f"Answer for question {index + 1} is out of range")
        correct_index = int(question.get("answer_index") or 0)
        is_correct = selected == correct_index
        if is_correct:
            score += 1
        results.append(
            {
                "question_id": str(question.get("id") or f"Q{index + 1}"),
                "selected_index": int(selected),
                "correct_index": correct_index,
                "is_correct": is_correct,
                "explanation": str(question.get("explanation") or ""),
            }
        )

    return results, score, len(questions)


async def submit_attempt(
    user_id: int,
    *,
    job_id: str,
    lesson_order: int,
    set_number: int,
    answers: list[int],
    graded: tuple[list[dict], int, int],
) -> dict[str, Any]:
    results, score, total = graded
    now = datetime.now(timezone.utc)
    doc = {
        "user_id": user_id,
        "job_id": job_id,
        "lesson_order": lesson_order,
        "set_number": set_number,
        "answers": [int(answer) for answer in answers],
        "score": score,
        "total": total,
        "results": results,
        "created_at": now,
    }
    db = get_mongo_db()
    inserted = await db[COLLECTION].insert_one(doc)
    doc["_id"] = inserted.inserted_id
    return serialize(doc)


async def list_attempts(
    user_id: int,
    *,
    job_id: str | None = None,
    lesson_order: int | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    query: dict[str, Any] = {"user_id": user_id}
    if job_id:
        query["job_id"] = job_id
    if lesson_order is not None:
        query["lesson_order"] = lesson_order

    db = get_mongo_db()
    cursor = db[COLLECTION].find(query).sort("created_at", -1).limit(limit)
    return [serialize(doc) async for doc in cursor]


async def best_scores(user_id: int, job_id: str) -> dict[int, int]:
    """Best percentage score per lesson for one plan."""
    db = get_mongo_db()
    cursor = db[COLLECTION].aggregate(
        [
            {"$match": {"user_id": user_id, "job_id": job_id, "total": {"$gt": 0}}},
            {
                "$group": {
                    "_id": "$lesson_order",
                    "best": {"$max": {"$divide": ["$score", "$total"]}},
                }
            },
        ]
    )
    scores: dict[int, int] = {}
    async for row in cursor:
        scores[int(row["_id"])] = int(round(float(row["best"]) * 100))
    return scores


async def stats(user_id: int) -> dict[str, Any]:
    db = get_mongo_db()
    collection = db[COLLECTION]
    quizzes_taken = await collection.count_documents({"user_id": user_id})

    average_score = 0
    cursor = collection.aggregate(
        [
            {"$match": {"user_id": user_id, "total": {"$gt": 0}}},
            {
                "$group": {
                    "_id": None,
                    "average": {"$avg": {"$divide": ["$score", "$total"]}},
                }
            },
        ]
    )
    async for row in cursor:
        average_score = int(round(float(row.get("average") or 0) * 100))

    recent_dates: list[datetime] = []
    date_cursor = collection.find(
        {"user_id": user_id}, {"created_at": 1}
    ).sort("created_at", -1).limit(400)
    async for doc in date_cursor:
        created = doc.get("created_at")
        if isinstance(created, datetime):
            recent_dates.append(created)

    return {
        "quizzes_taken": quizzes_taken,
        "average_score": average_score,
        "activity_dates": recent_dates,
    }


async def delete_for_job(user_id: int, job_id: str) -> None:
    db = get_mongo_db()
    await db[COLLECTION].delete_many({"user_id": user_id, "job_id": job_id})
