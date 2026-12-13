from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from strawberry.fastapi import GraphQLRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes import auth, health, storage
from app.core.config import get_settings
from app.db.mongo import close_mongo, ping_mongo
from app.db.postgres import Base, engine, get_db
from app.db.s3 import ensure_bucket_exists
from app.graphql.schema import schema

# Import models so metadata is registered for table creation.
from app.models import user as _user  # noqa: F401

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables for the initial boilerplate (auth). Replace with Alembic migrations later.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Best-effort connectivity checks / setup for local dev.
    try:
        await ping_mongo()
    except Exception:
        pass

    try:
        ensure_bucket_exists()
    except Exception:
        # S3/RustFS may not be configured yet; API should still boot for auth/db work.
        pass

    yield

    await close_mongo()
    await engine.dispose()


app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# GraphQL context: expose request + DB session + settings to resolvers.
async def _context_getter(request: Request, db: AsyncSession = Depends(get_db)):
    return {"request": request, "db": db, "settings": settings}

graphql_app = GraphQLRouter(schema, context_getter=_context_getter)

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(storage.router, prefix=settings.api_prefix)
app.include_router(graphql_app, prefix=f"{settings.api_prefix}/graphql", tags=["graphql"])


@app.get("/")
async def root() -> dict:
    return {
        "service": settings.app_name,
        "docs": "/docs",
        "health": f"{settings.api_prefix}/health",
        "graphql": f"{settings.api_prefix}/graphql",
    }
