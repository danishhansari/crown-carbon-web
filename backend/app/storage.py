from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

from fastapi import HTTPException, UploadFile, status

from starlette.concurrency import run_in_threadpool

from .config import Settings
from .watermark import FORMATS, brand_photo

ALLOWED_EXTENSIONS: Dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}

ALLOWED_CONTENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
    "image/svg+xml",
}


@dataclass
class StoredFile:
    storage_backend: str
    storage_key: str
    public_url: str
    mime_type: str
    size_bytes: int


def sanitize_segment(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw.strip().lower()).strip("-.")
    return cleaned or "asset"


def resolve_public_url(public_url: str, settings: Settings) -> str:
    if public_url.startswith("http://") or public_url.startswith("https://"):
        return public_url
    base = settings.public_base_url.rstrip("/")
    path = public_url if public_url.startswith("/") else f"/{public_url}"
    return f"{base}{path}"


async def save_upload(
    file: UploadFile,
    section: str,
    slot_key: str,
    settings: Settings,
    *,
    gallery: bool = False,
) -> StoredFile:
    original_name = Path(file.filename or "upload.jpg").name
    ext = Path(original_name).suffix.lower()
    extensions = ALLOWED_EXTENSIONS
    if gallery:
        extensions = {k: v for k, v in extensions.items() if k != ".svg"}
        extensions[".mp4"] = "video/mp4"
    if ext not in extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(extensions))}",
        )

    content_type = (file.content_type or extensions[ext]).lower()
    if content_type not in (set(extensions.values()) | {"image/jpg"}) or (gallery and content_type.replace("image/jpg", "image/jpeg") != extensions[ext]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{content_type}'.",
        )

    data = await file.read(settings.max_upload_bytes + 1)
    size_bytes = len(data)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if size_bytes > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.max_upload_bytes // (1024 * 1024)} MB.",
        )

    safe_section = sanitize_segment(section)
    safe_slot = sanitize_segment(slot_key)
    storage_key = f"{safe_section}/{safe_slot}-{uuid.uuid4().hex[:10]}{ext}"
    normalized_mime = extensions[ext]
    if normalized_mime in FORMATS:
        data = await run_in_threadpool(brand_photo, data, normalized_mime)
        size_bytes = len(data)
    elif normalized_mime == "video/mp4":
        validate_gallery_video(data)

    if settings.storage_backend.lower() == "s3":
        return _save_to_s3(data, storage_key, normalized_mime, size_bytes, settings)

    return _save_to_local(data, storage_key, normalized_mime, size_bytes, settings)


def validate_gallery_video(data: bytes) -> None:
    import av
    from io import BytesIO

    try:
        with av.open(BytesIO(data)) as container:
            if "mp4" not in container.format.name.split(",") or not container.streams.video:
                raise ValueError
            if not container.duration or not 0 < container.duration <= 30 * av.time_base:
                raise HTTPException(422, "Choose an MP4 video up to 30 seconds long.")
    except (ValueError, OSError):
        raise HTTPException(422, "Choose a readable MP4 video.")


def _save_to_local(
    data: bytes,
    storage_key: str,
    mime_type: str,
    size_bytes: int,
    settings: Settings,
) -> StoredFile:
    upload_root = Path(settings.upload_dir).resolve()
    target_path = (upload_root / storage_key).resolve()
    if os.path.commonpath([str(upload_root), str(target_path)]) != str(upload_root):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage key path.",
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(data)

    return StoredFile(
        storage_backend="local",
        storage_key=storage_key,
        public_url=f"/uploads/{storage_key}",
        mime_type=mime_type,
        size_bytes=size_bytes,
    )


def _save_to_s3(
    data: bytes,
    storage_key: str,
    mime_type: str,
    size_bytes: int,
    settings: Settings,
) -> StoredFile:
    if not settings.s3_bucket or not settings.s3_public_base_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="S3 storage selected but S3_BUCKET / S3_PUBLIC_BASE_URL are not configured.",
        )

    import boto3
    from botocore.config import Config

    client_kwargs = {
        "region_name": settings.s3_region or "auto",
        "config": Config(s3={"addressing_style": "path"}),
    }
    if settings.s3_endpoint_url:
        client_kwargs["endpoint_url"] = settings.s3_endpoint_url
    if settings.s3_access_key_id and settings.s3_secret_access_key:
        client_kwargs["aws_access_key_id"] = settings.s3_access_key_id
        client_kwargs["aws_secret_access_key"] = settings.s3_secret_access_key

    s3 = boto3.client("s3", **client_kwargs)
    s3.put_object(
        Bucket=settings.s3_bucket,
        Key=storage_key,
        Body=data,
        ContentType=mime_type,
        CacheControl="public, max-age=31536000, immutable",
    )

    public_base = settings.s3_public_base_url.rstrip("/")
    return StoredFile(
        storage_backend="s3",
        storage_key=storage_key,
        public_url=f"{public_base}/{storage_key}",
        mime_type=mime_type,
        size_bytes=size_bytes,
    )


def delete_stored_file(
    storage_backend: str,
    storage_key: str,
    settings: Settings,
) -> None:
    if not storage_key:
        return

    if storage_backend == "local":
        upload_root = Path(settings.upload_dir).resolve()
        target_path = (upload_root / storage_key).resolve()
        if (
            os.path.commonpath([str(upload_root), str(target_path)]) == str(upload_root)
            and target_path.is_file()
        ):
            target_path.unlink()
    elif storage_backend == "s3" and settings.s3_bucket:
        import boto3

        from botocore.config import Config
        client_kwargs = {"region_name": settings.s3_region or "auto", "config": Config(s3={"addressing_style": "path"})}
        if settings.s3_endpoint_url:
            client_kwargs["endpoint_url"] = settings.s3_endpoint_url
        if settings.s3_access_key_id and settings.s3_secret_access_key:
            client_kwargs["aws_access_key_id"] = settings.s3_access_key_id
            client_kwargs["aws_secret_access_key"] = settings.s3_secret_access_key
        s3 = boto3.client("s3", **client_kwargs)
        s3.delete_object(Bucket=settings.s3_bucket, Key=storage_key)
