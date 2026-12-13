from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.s3 import ensure_bucket_exists, get_s3_client
from app.models.user import User

router = APIRouter(prefix="/storage", tags=["storage"])


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_file(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
) -> dict:
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename is required")

    bucket = ensure_bucket_exists()
    key = f"uploads/users/{current_user.id}/{uuid4().hex}-{file.filename}"
    content_type = file.content_type or "application/octet-stream"

    client = get_s3_client()
    try:
        client.upload_fileobj(
            file.file,
            bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"S3 upload failed: {exc}") from exc

    return {
        "bucket": bucket,
        "key": key,
        "filename": file.filename,
        "content_type": content_type,
        "uploaded_by": current_user.id,
        "url": f"{settings.s3_endpoint_url.rstrip('/')}/{bucket}/{key}",
    }
