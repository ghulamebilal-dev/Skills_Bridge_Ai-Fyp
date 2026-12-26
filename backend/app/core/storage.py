"""Storage abstraction. LocalStorage persists to a Docker volume in Phase 1;
an S3/MinIO implementation can replace it behind the same interface without
touching business logic. Private objects are only ever served through
authenticated endpoints — there is no public URL for them."""
import uuid
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException, UploadFile

from app.core.config import get_settings

IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
DOCUMENT_TYPES = {**IMAGE_TYPES, "application/pdf": ".pdf"}


class Storage(Protocol):
    def save(self, bucket: str, data: bytes, extension: str) -> str: ...
    def read(self, bucket: str, key: str) -> bytes: ...
    def delete(self, bucket: str, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root)

    def _path(self, bucket: str, key: str) -> Path:
        if "/" in key or ".." in key:
            raise HTTPException(404, "File not found")
        return self.root / bucket / key

    def save(self, bucket: str, data: bytes, extension: str) -> str:
        key = f"{uuid.uuid4()}{extension}"
        path = self._path(bucket, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def read(self, bucket: str, key: str) -> bytes:
        path = self._path(bucket, key)
        if not path.exists():
            raise HTTPException(404, "File not found")
        return path.read_bytes()

    def delete(self, bucket: str, key: str) -> None:
        self._path(bucket, key).unlink(missing_ok=True)


def get_storage() -> Storage:
    return LocalStorage(get_settings().storage_dir)


async def validate_upload(file: UploadFile, allowed: dict[str, str]) -> tuple[bytes, str]:
    if file.content_type not in allowed:
        raise HTTPException(415, f"Unsupported file type: {file.content_type}")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    # Stream with a hard cap so an oversized upload cannot exhaust memory.
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(413, f"File exceeds {get_settings().max_upload_mb} MB limit")
        chunks.append(chunk)
    data = b"".join(chunks)
    if len(data) == 0:
        raise HTTPException(400, "Empty file")
    # Basic magic-byte check so a renamed executable cannot pass as an image/PDF.
    signatures = {".jpg": b"\xff\xd8\xff", ".png": b"\x89PNG", ".pdf": b"%PDF"}
    ext = allowed[file.content_type]
    if ext in signatures and not data.startswith(signatures[ext]):
        raise HTTPException(415, "File content does not match its declared type")
    if ext == ".webp" and not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise HTTPException(415, "File content does not match its declared type")
    return data, ext
