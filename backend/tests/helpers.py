"""Shared helpers for repository tests."""

import io
from typing import Any

from app.storage.database import Database


class FakeUpload:
    """The parts of an uploaded file the service reads."""

    def __init__(self, data: bytes, filename: str | None = "demo.zip") -> None:
        self.filename = filename
        self._data = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self._data.read(size)


def execute(database: Database, sql: str, *values: Any) -> None:
    with database.transaction() as connection:
        connection.execute(sql, values)
