"""SQL for the files of a version. Callers own the connection and transaction."""

import sqlite3
from collections.abc import Iterable
from uuid import uuid4

from app.repositories.models import IndexedFile, SkippedFileRecord, SkipReason


def insert_files(
    connection: sqlite3.Connection, version_id: int, files: Iterable[IndexedFile]
) -> None:
    connection.executemany(
        "insert into file (id, version_id, path, language, kind, size_bytes, line_count, "
        "status, skip_reason, parse_status, content, redaction_count) "
        "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                str(uuid4()),
                version_id,
                item.path,
                item.language,
                item.kind,
                item.size_bytes,
                item.line_count,
                item.status,
                item.skip_reason,
                item.parse_status,
                item.content,
                item.redaction_count,
            )
            for item in files
        ],
    )


def skipped_files(
    connection: sqlite3.Connection,
    version_id: int,
    reason: SkipReason | None,
    after_path: str | None,
    limit: int,
) -> list[SkippedFileRecord]:
    rows = connection.execute(
        "select path, skip_reason from file where version_id = ? and status = 'skipped' "
        "and (? is null or skip_reason = ?) and (? is null or path > ?) "
        "order by path limit ?",
        (version_id, reason, reason, after_path, after_path, limit),
    ).fetchall()
    return [
        SkippedFileRecord.model_validate({"path": row["path"], "reason": row["skip_reason"]})
        for row in rows
    ]
