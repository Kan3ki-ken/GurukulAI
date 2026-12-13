from __future__ import annotations

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from app.core.config import get_settings


@lru_cache
def get_s3_client():
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id or None,
        aws_secret_access_key=settings.s3_secret_access_key or None,
        use_ssl=settings.s3_use_ssl,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_bucket_exists(bucket_name: str | None = None) -> str:
    settings = get_settings()
    bucket = bucket_name or settings.s3_bucket_name
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=bucket)
    except Exception:
        kwargs: dict[str, Any] = {"Bucket": bucket}
        if settings.s3_region and settings.s3_region != "us-east-1":
            kwargs["CreateBucketConfiguration"] = {"LocationConstraint": settings.s3_region}
        client.create_bucket(**kwargs)
    return bucket


def upload_bytes(*, key: str, data: bytes, content_type: str, bucket: str | None = None) -> dict[str, Any]:
    settings = get_settings()
    bucket = ensure_bucket_exists(bucket)
    client = get_s3_client()
    client.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)
    return {
        "bucket": bucket,
        "key": key,
        "content_type": content_type,
        "size": len(data),
        "url": f"{settings.s3_endpoint_url.rstrip('/')}/{bucket}/{key}",
    }


def download_bytes(*, key: str, bucket: str | None = None) -> bytes:
    settings = get_settings()
    bucket = bucket or settings.s3_bucket_name
    client = get_s3_client()
    obj = client.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read()
