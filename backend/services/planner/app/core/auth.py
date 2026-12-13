from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import Header, HTTPException, status

from app.core.config import get_settings


@dataclass
class AuthenticatedUser:
    id: int
    email: str
    full_name: str | None = None
    is_active: bool = True
    is_superuser: bool = False


ME_QUERY = """
query Me {
  me {
    id
    email
    fullName
    isActive
    isSuperuser
  }
}
"""


async def verify_bearer_token_with_api(authorization: str | None) -> AuthenticatedUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = get_settings()
    url = f"{settings.api_service_url.rstrip('/')}{settings.api_service_graphql_path}"
    headers = {"Authorization": authorization, "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json={"query": ME_QUERY}, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Auth service unavailable: {exc}",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token verification failed")

    payload: dict[str, Any] = resp.json()
    if payload.get("errors") or not payload.get("data", {}).get("me"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    me = payload["data"]["me"]
    if not me.get("isActive", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")

    return AuthenticatedUser(
        id=int(me["id"]),
        email=me["email"],
        full_name=me.get("fullName"),
        is_active=bool(me.get("isActive", True)),
        is_superuser=bool(me.get("isSuperuser", False)),
    )


async def get_current_user(authorization: str | None = Header(default=None)) -> AuthenticatedUser:
    return await verify_bearer_token_with_api(authorization)
