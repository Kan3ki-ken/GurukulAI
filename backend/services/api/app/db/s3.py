from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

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
    except ClientError:
        create_kwargs: dict[str, Any] = {"Bucket": bucket}
        # MinIO/RustFS commonly accepts this; region handling varies by provider.
        if settings.s3_region and settings.s3_region != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {"LocationConstraint": settings.s3_region}
        client.create_bucket(**create_kwargs)
    return bucket


def ping_s3() -> bool:
    try:
        settings = get_settings()
        client = get_s3_client()
        # RustFS/MinIO deployments often deny ListBuckets while allowing access
        # to the configured bucket, so probe the bucket we actually use.
        client.head_bucket(Bucket=settings.s3_bucket_name)
        return True
    except Exception:
        return False
