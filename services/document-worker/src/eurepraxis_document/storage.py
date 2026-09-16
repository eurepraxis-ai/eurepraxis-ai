"""S3-compatible object storage access, mirroring the Rust side.

Ingestion writes documents here; this worker reads them back. Both talk to
MinIO locally and S3 in production.
"""

from __future__ import annotations

import os

import boto3
from botocore.client import Config


def client():
    return boto3.client(
        "s3",
        endpoint_url=os.getenv("S3_ENDPOINT", "http://localhost:9000"),
        aws_access_key_id=os.getenv("MINIO_ROOT_USER", "eurepraxis"),
        aws_secret_access_key=os.getenv("MINIO_ROOT_PASSWORD", "changeme-local-only"),
        # MinIO serves buckets as path segments, not DNS subdomains.
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )


def get(key: str, bucket: str | None = None) -> bytes:
    bucket = bucket or os.getenv("S3_BUCKET", "eurepraxis")
    return client().get_object(Bucket=bucket, Key=key)["Body"].read()
