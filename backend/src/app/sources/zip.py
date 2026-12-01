"""Receive an uploaded ZIP: stream it to disk with a size cap, check its type and hash it."""

import asyncio
import hashlib
import re
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.core.errors import AppError, ErrorCode

CHUNK_BYTES = 1024 * 1024
MAX_NAME_CHARS = 200
# A local file header, or the end record of an empty archive.
_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06")


class Upload(Protocol):
    @property
    def filename(self) -> str | None: ...

    async def read(self, size: int = -1) -> bytes: ...


class ReceivedZip(BaseModel):
    model_config = ConfigDict(frozen=True)

    sha256: str
    size: int


def limit_error(limit: str, value: int, actual: int) -> AppError:
    return AppError(
        ErrorCode.LIMIT_EXCEEDED,
        f"The upload exceeds the limit {limit}: {actual:,} against a maximum of {value:,}.",
        details={"limit": limit, "value": value, "actual": actual},
    )


def _not_a_zip() -> AppError:
    return AppError(
        ErrorCode.INVALID_ARCHIVE,
        "Only ZIP files can be uploaded.",
        details={"reason": "not_zip"},
    )


async def receive_zip(upload: Upload, destination: Path, max_bytes: int) -> ReceivedZip:
    """Write the upload to `destination`. The caller removes the file if this fails."""

    if not (upload.filename or "").lower().endswith(".zip"):
        raise _not_a_zip()
    digest = hashlib.sha256()
    size = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as target:
        while chunk := await upload.read(CHUNK_BYTES):
            if size == 0 and not chunk.startswith(_SIGNATURES):
                raise _not_a_zip()
            size += len(chunk)
            if size > max_bytes:
                raise limit_error("max_zip_bytes", max_bytes, size)
            digest.update(chunk)
            await asyncio.to_thread(target.write, chunk)
    if size == 0:
        raise AppError(
            ErrorCode.INVALID_ARCHIVE, "The file is empty.", details={"reason": "corrupt"}
        )
    return ReceivedZip(sha256=digest.hexdigest(), size=size)


def _clean_name(text: str) -> str:
    return "".join(character for character in text if character.isprintable()).strip()


def zip_repository_name(filename: str | None, requested: str | None) -> str:
    """The chosen name, or the file name without its folder and `.zip`."""

    chosen = _clean_name(requested or "")
    if len(chosen) > MAX_NAME_CHARS:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            f"The name can be at most {MAX_NAME_CHARS} characters.",
            details={"field": "name"},
        )
    if chosen:
        return chosen
    base = re.split(r"[/\\]", filename or "")[-1]
    stem = base[:-4] if base.lower().endswith(".zip") else base
    return _clean_name(stem)[:MAX_NAME_CHARS] or "repository"
