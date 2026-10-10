"""Document bytes, in a bucket or in a directory.

A PDF or an XML file is written once by ingestion and read back by the parser.
Hosted, that is S3. Locally it is a directory, because a bucket server is one
more thing a Bench user would have to run to read a paper they already have.

Keys are content-addressed and contain slashes, so they map onto nested paths
directly. They are still checked: a key is data from a stored record, and a
record is only as trustworthy as whatever wrote it. One `..` would otherwise
read or overwrite a file outside the directory.
"""

from __future__ import annotations

import os
from pathlib import Path

from eurepraxis_store import data_dir, local


class ObjectMissingError(KeyError):
    """No object under that key, in either backend."""


def objects_dir() -> Path:
    return data_dir() / "objects"


def _path(key: str) -> Path:
    """Where a key lives on disk, refusing anything that escapes the root."""
    root = objects_dir().resolve()
    candidate = (root / key.lstrip("/")).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError(f"key escapes the object directory: {key!r}")
    return candidate


def _s3():
    import boto3
    from botocore.client import Config

    return boto3.client(
        "s3",
        endpoint_url=os.getenv("S3_ENDPOINT", "http://localhost:9000"),
        aws_access_key_id=os.getenv("MINIO_ROOT_USER", "eurepraxis"),
        aws_secret_access_key=os.getenv("MINIO_ROOT_PASSWORD", "changeme-local-only"),
        # MinIO serves buckets as path segments, not DNS subdomains.
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )


def bucket() -> str:
    return os.getenv("S3_BUCKET", "eurepraxis")


def get(key: str, bucket_name: str | None = None) -> bytes:
    """Read one object."""
    if local():
        path = _path(key)
        try:
            return path.read_bytes()
        except FileNotFoundError as exc:
            raise ObjectMissingError(key) from exc

    from botocore.exceptions import ClientError

    try:
        return _s3().get_object(Bucket=bucket_name or bucket(), Key=key)["Body"].read()
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
            raise ObjectMissingError(key) from exc
        raise


def put(key: str, data: bytes, media_type: str = "application/octet-stream") -> None:
    """Write one object, replacing whatever was there."""
    if local():
        path = _path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Written beside the target and moved into place, so a reader never
        # sees a half-written document if this is interrupted.
        temporary = path.with_name(path.name + ".partial")
        temporary.write_bytes(data)
        temporary.replace(path)
        return

    _s3().put_object(Bucket=bucket(), Key=key, Body=data, ContentType=media_type)


def exists(key: str) -> bool:
    if local():
        return _path(key).is_file()

    from botocore.exceptions import ClientError

    try:
        _s3().head_object(Bucket=bucket(), Key=key)
        return True
    except ClientError:
        return False
