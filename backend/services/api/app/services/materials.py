from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

from app.core.config import get_settings
from app.db.mongo import get_mongo_db
from app.db.s3 import ensure_bucket_exists, get_s3_client

COLLECTION = "study_materials"

_UUID_PREFIX = re.compile(r"^[0-9a-fA-F]{32}-(.+)$")


def _identifier(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise ValueError("Invalid study material id") from exc


def _filename_from_key(key: str) -> str:
    name = key.rsplit("/", 1)[-1]
    match = _UUID_PREFIX.match(name)
    return match.group(1) if match else name


def serialize(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc.get("_id")),
        "user_id": int(doc.get("user_id") or 0),
        "key": str(doc.get("key") or ""),
        "filename": str(doc.get("filename") or "material"),
        "content_type": doc.get("content_type"),
        "size": int(doc["size"]) if doc.get("size") is not None else None,
        "status": str(doc.get("status") or "uploaded"),
        "chapters": [str(chapter) for chapter in (doc.get("chapters") or [])],
        "created_at": doc.get("created_at") or datetime.now(timezone.utc),
    }


def _assert_owned_key(user_id: int, key: str) -> None:
    if not re.search(rf"(?:^|/)users/{user_id}/", key):
        raise ValueError("You can only register uploads that belong to you")


async def register_material(user_id: int, key: str) -> dict[str, Any]:
    key = (key or "").strip()
    if not key:
        raise ValueError("Storage key is required")
    _assert_owned_key(user_id, key)

    settings = get_settings()
    bucket = ensure_bucket_exists()
    client = get_s3_client()
    try:
        head = client.head_object(Bucket=bucket, Key=key)
    except Exception as exc:
        raise ValueError(f"Uploaded object not found: {key}") from exc

    now = datetime.now(timezone.utc)
    content_type = head.get("ContentType") or "application/octet-stream"
    size = int(head.get("ContentLength") or 0)
    doc = {
        "user_id": user_id,
        "key": key,
        "bucket": bucket,
        "filename": _filename_from_key(key),
        "content_type": content_type,
        "size": size,
        "status": "uploaded",
        "chapters": [],
        "created_at": now,
        "updated_at": now,
    }

    db = get_mongo_db()
    await db[COLLECTION].update_one(
        {"user_id": user_id, "key": key},
        {
            "$setOnInsert": {
                "user_id": user_id,
                "key": key,
                "created_at": now,
                "chapters": [],
            },
            "$set": {
                "bucket": bucket,
                "filename": doc["filename"],
                "content_type": content_type,
                "size": size,
                "status": "uploaded",
                "updated_at": now,
            },
        },
        upsert=True,
    )
    saved = await db[COLLECTION].find_one({"user_id": user_id, "key": key})
    if saved is None:
        raise ValueError("Failed to register study material")
    return serialize(saved)


async def list_materials(user_id: int, limit: int = 100) -> list[dict[str, Any]]:
    db = get_mongo_db()
    cursor = db[COLLECTION].find({"user_id": user_id}).sort("created_at", -1).limit(limit)
    return [serialize(doc) async for doc in cursor]


async def get_materials_by_ids(user_id: int, material_ids: list[str]) -> list[dict[str, Any]]:
    if not material_ids:
        return []
    object_ids = []
    seen: set[ObjectId] = set()
    for material_id in material_ids:
        oid = _identifier(material_id)
        if oid in seen:
            continue
        seen.add(oid)
        object_ids.append(oid)

    db = get_mongo_db()
    cursor = db[COLLECTION].find({"_id": {"$in": object_ids}, "user_id": user_id})
    docs = {doc["_id"]: doc async for doc in cursor}
    if len(docs) != len(object_ids):
        raise ValueError("One or more study materials were not found")

    ordered = []
    for oid in object_ids:
        doc = docs.get(oid)
        if doc is not None:
            ordered.append(serialize(doc))
    return ordered


async def delete_material(user_id: int, material_id: str) -> bool:
    oid = _identifier(material_id)
    db = get_mongo_db()
    doc = await db[COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        return False

    settings = get_settings()
    bucket = doc.get("bucket") or settings.s3_bucket_name
    key = doc.get("key")
    if key:
        try:
            get_s3_client().delete_object(Bucket=bucket, Key=key)
        except Exception:
            # Deleting metadata should still succeed if S3 is temporarily unavailable.
            pass

    result = await db[COLLECTION].delete_one({"_id": oid, "user_id": user_id})
    return result.deleted_count > 0
