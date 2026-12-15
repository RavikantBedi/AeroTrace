"""Content-addressed evidence, local for development or S3-compatible MinIO."""

import hashlib
import io
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from minio import Minio

from .store import settings

ROOT = Path("data/generated/evidence")


def client() -> Minio:
    return Minio(
        settings.minio_endpoint,
        settings.minio_access_key,
        settings.minio_secret_key.get_secret_value(),
        secure=settings.minio_secure,
    )


def put(bucket: str, content: bytes) -> str:
    key = hashlib.sha256(content).hexdigest()
    if settings.storage_backend == "minio":
        store = client()
        if not store.bucket_exists(bucket):
            store.make_bucket(bucket)
        store.put_object(bucket, key, io.BytesIO(content), len(content))
    else:
        if settings.is_production:
            raise RuntimeError("Shared object storage required")
        folder = ROOT / bucket
        folder.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=folder, delete=False) as stream:
            stream.write(content)
        os.replace(stream.name, folder / key)
    return key


def read(bucket: str, key: str) -> bytes:
    if settings.storage_backend == "minio":
        response = client().get_object(bucket, key)
        try:
            content = response.read()
        finally:
            response.close()
            response.release_conn()
    else:
        content = (ROOT / bucket / key).read_bytes()
    if hashlib.sha256(content).hexdigest() != key:
        raise ValueError("Evidence checksum mismatch")
    return content
