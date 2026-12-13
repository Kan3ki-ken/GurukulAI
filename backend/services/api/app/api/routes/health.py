from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.db.mongo import ping_mongo
from app.db.postgres import engine
from app.db.s3 import ping_s3

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    settings = get_settings()

    db_ok = False
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    mongo_ok = await ping_mongo()
    s3_ok = ping_s3()

    return {
        "status": "ok" if (db_ok and mongo_ok) else "degraded",
        "service": settings.app_name,
        "env": settings.app_env,
        "checks": {
            "postgres": db_ok,
            "mongo": mongo_ok,
            "s3": s3_ok,
        },
    }
