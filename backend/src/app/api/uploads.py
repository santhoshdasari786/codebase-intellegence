"""Read a multipart upload without letting it grow past the size limit."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import Request
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.types import Message

from app.core.errors import AppError, ErrorCode
from app.sources.zip import limit_error

# Room for the multipart boundaries, headers and the name field around the file.
FORM_OVERHEAD_BYTES = 64 * 1024
_MAX_FIELD_BYTES = 4 * 1024


class ZipForm:
    def __init__(self, file: UploadFile, name: str | None) -> None:
        self.file = file
        self.name = name


def _invalid_form() -> AppError:
    return AppError(
        ErrorCode.INVALID_REQUEST,
        "Send a multipart form with one ZIP file in the field `file`.",
        details={"field": "file"},
    )


@asynccontextmanager
async def zip_form(request: Request, max_bytes: int) -> AsyncGenerator[ZipForm]:
    """Parse the upload form. The temporary files are removed when the block ends."""

    allowed = max_bytes + FORM_OVERHEAD_BYTES
    declared = request.headers.get("content-length", "")
    if declared.isdecimal() and int(declared) > allowed:
        raise limit_error("max_zip_bytes", max_bytes, int(declared))
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise _invalid_form()

    received = 0

    async def limited_receive() -> Message:
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > allowed:
            raise limit_error("max_zip_bytes", max_bytes, received)
        return message

    limited = Request(request.scope, limited_receive)
    try:
        form = await limited.form(max_files=1, max_fields=1, max_part_size=_MAX_FIELD_BYTES)
    except (HTTPException, KeyError, ValueError) as error:
        # A body that is not well-formed multipart.
        raise _invalid_form() from error
    try:
        file = form.get("file")
        name = form.get("name")
        if not isinstance(file, UploadFile) or not (name is None or isinstance(name, str)):
            raise _invalid_form()
        yield ZipForm(file, name)
    finally:
        await form.close()
