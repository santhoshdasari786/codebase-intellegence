"""Opaque page cursors: the sort position of the last item shown."""

import base64
import binascii

from pydantic import TypeAdapter, ValidationError

from app.core.errors import AppError, ErrorCode


def encode_cursor[T](position: T, adapter: TypeAdapter[T]) -> str:
    return base64.urlsafe_b64encode(adapter.dump_json(position)).decode("ascii")


def decode_cursor[T](cursor: str, adapter: TypeAdapter[T]) -> T:
    try:
        return adapter.validate_json(base64.b64decode(cursor, altchars=b"-_", validate=True))
    except (binascii.Error, ValueError, ValidationError) as error:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "The page cursor is not valid.",
            details={"field": "cursor"},
        ) from error
