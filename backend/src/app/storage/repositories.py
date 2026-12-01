"""SQL for repositories, versions and jobs. Callers own the connection and transaction."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from app.repositories.models import (
    JobRecord,
    RepositoryDetail,
    RepositoryRecord,
    VersionRecord,
    VersionSummaryData,
)

_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def format_time(moment: datetime) -> str:
    """A fixed-width UTC text, so times sort correctly as text."""

    return moment.astimezone(UTC).strftime(_TIME_FORMAT)


def _row_values(row: sqlite3.Row) -> dict[str, object]:
    return {key: cast("object", row[key]) for key in row.keys()}  # noqa: SIM118 - Row is not a dict


def insert_repository(connection: sqlite3.Connection, repository: RepositoryRecord) -> None:
    connection.execute(
        "insert into repository (id, name, source_type, source_key, source_url, ref, "
        "created_at, updated_at) values (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(repository.id),
            repository.name,
            repository.source_type,
            repository.source_key,
            repository.source_url,
            repository.ref,
            format_time(repository.created_at),
            format_time(repository.updated_at),
        ),
    )


def insert_job(connection: sqlite3.Connection, job: JobRecord) -> None:
    connection.execute(
        "insert into ingestion_job (id, repository_id, kind, status, trace_id, created_at) "
        "values (?, ?, ?, ?, ?, ?)",
        (
            str(job.id),
            str(job.repository_id),
            job.kind,
            job.status,
            job.trace_id,
            format_time(job.created_at),
        ),
    )


def find_by_source(connection: sqlite3.Connection, source_key: str) -> RepositoryRecord | None:
    """The repository holding this source, either published or being built."""

    row = connection.execute(
        "select * from repository where source_key = ? "
        "union all "
        "select repository.* from repository join repository_version "
        "on repository_version.repository_id = repository.id "
        "where repository_version.status = 'staging' and repository_version.revision = ? "
        "limit 1",
        (source_key, source_key),
    ).fetchone()
    return RepositoryRecord.model_validate(_row_values(row)) if row else None


def get_repository(connection: sqlite3.Connection, repository_id: UUID) -> RepositoryRecord | None:
    row = connection.execute(
        "select * from repository where id = ?", (str(repository_id),)
    ).fetchone()
    return RepositoryRecord.model_validate(_row_values(row)) if row else None


def list_repositories(
    connection: sqlite3.Connection, after: tuple[str, str] | None, limit: int
) -> list[RepositoryRecord]:
    """Newest first. `after` is the (created_at, id) of the last row already seen."""

    created_at, repository_id = after or (None, None)
    rows = connection.execute(
        "select * from repository where delete_requested_at is null "
        "and (? is null or (created_at, id) < (?, ?)) "
        "order by created_at desc, id desc limit ?",
        (created_at, created_at, repository_id, limit),
    ).fetchall()
    return [RepositoryRecord.model_validate(_row_values(row)) for row in rows]


def _version(connection: sqlite3.Connection, version_id: int) -> VersionRecord | None:
    row = connection.execute(
        "select * from repository_version where id = ?", (version_id,)
    ).fetchone()
    if row is None:
        return None
    values = _row_values(row)
    summary = values.pop("summary")
    parsed = (
        VersionSummaryData.model_validate_json(summary)
        if isinstance(summary, str)
        else VersionSummaryData()
    )
    return VersionRecord.model_validate({**values, "summary": parsed})


def job_from_row(row: sqlite3.Row) -> JobRecord:
    values = _row_values(row)
    details = values.pop("error_details")
    parsed: object = json.loads(details) if isinstance(details, str) else {}
    return JobRecord.model_validate({**values, "error_details": parsed})


def latest_job(connection: sqlite3.Connection, repository_id: UUID) -> JobRecord | None:
    row = connection.execute(
        "select * from ingestion_job where repository_id = ? "
        "order by created_at desc, rowid desc limit 1",
        (str(repository_id),),
    ).fetchone()
    return job_from_row(row) if row else None


def job_ids(connection: sqlite3.Connection, repository_id: UUID) -> list[UUID]:
    rows = connection.execute(
        "select id from ingestion_job where repository_id = ?", (str(repository_id),)
    ).fetchall()
    return [UUID(row["id"]) for row in rows]


def detail(connection: sqlite3.Connection, repository: RepositoryRecord) -> RepositoryDetail:
    version_id = repository.current_version_id
    return RepositoryDetail(
        repository=repository,
        current_version=None if version_id is None else _version(connection, version_id),
        latest_job=latest_job(connection, repository.id),
    )


def request_deletion(connection: sqlite3.Connection, repository_id: UUID, moment: datetime) -> None:
    """Hide the repository at once and cancel its job. Safe to repeat."""

    stamp = format_time(moment)
    connection.execute(
        "update repository set delete_requested_at = coalesce(delete_requested_at, ?), "
        "updated_at = ? where id = ?",
        (stamp, stamp, str(repository_id)),
    )
    connection.execute(
        "update ingestion_job set status = 'cancelled', finished_at = ? "
        "where repository_id = ? and status in ('queued', 'running')",
        (stamp, str(repository_id)),
    )


def delete_repository(connection: sqlite3.Connection, repository_id: UUID) -> None:
    """Remove every row of a repository. Versions and jobs follow by cascade."""

    connection.execute("delete from repository where id = ?", (str(repository_id),))
