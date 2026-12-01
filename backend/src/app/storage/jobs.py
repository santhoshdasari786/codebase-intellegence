"""SQL for running jobs and publishing versions. Callers own the transaction."""

import json
import sqlite3
from datetime import datetime
from uuid import UUID

from app.core.errors import AppError
from app.repositories.models import JobRecord, Stage, VersionSummaryData
from app.storage.repositories import format_time, job_from_row


def claim_next(connection: sqlite3.Connection, moment: datetime) -> JobRecord | None:
    """Mark the oldest queued job as running and return it."""

    row = connection.execute(
        "update ingestion_job set status = 'running', started_at = ? where id = ("
        "select ingestion_job.id from ingestion_job join repository "
        "on repository.id = ingestion_job.repository_id "
        "where ingestion_job.status = 'queued' and repository.delete_requested_at is null "
        "order by ingestion_job.created_at, ingestion_job.rowid limit 1) returning *",
        (format_time(moment),),
    ).fetchone()
    return job_from_row(row) if row else None


def set_stage(connection: sqlite3.Connection, job_id: UUID, stage: Stage, total: int) -> None:
    connection.execute(
        "update ingestion_job set stage = ?, progress_done = 0, progress_total = ? where id = ?",
        (stage, total, str(job_id)),
    )


def set_progress(connection: sqlite3.Connection, job_id: UUID, done: int, total: int) -> None:
    connection.execute(
        "update ingestion_job set progress_done = ?, progress_total = ? where id = ?",
        (done, total, str(job_id)),
    )


def fail(connection: sqlite3.Connection, job_id: UUID, error: AppError, moment: datetime) -> None:
    """Record why a running job ended. A cancelled job is left as it is."""

    connection.execute(
        "update ingestion_job set status = 'failed', error_code = ?, error_message = ?, "
        "error_details = ?, finished_at = ? where id = ? and status = 'running'",
        (
            error.code.value,
            error.message,
            json.dumps(error.details),
            format_time(moment),
            str(job_id),
        ),
    )


def succeed(connection: sqlite3.Connection, job_id: UUID, moment: datetime) -> bool:
    """False if the job is no longer running, so nothing may be published."""

    cursor = connection.execute(
        "update ingestion_job set status = 'succeeded', finished_at = ? "
        "where id = ? and status = 'running' and exists (select 1 from repository "
        "where repository.id = ingestion_job.repository_id and delete_requested_at is null)",
        (format_time(moment), str(job_id)),
    )
    return cursor.rowcount == 1


def create_staging_version(
    connection: sqlite3.Connection, job: JobRecord, revision: str, model: str, dimensions: int
) -> int:
    row = connection.execute(
        "insert into repository_version (repository_id, status, revision, embedding_model, "
        "embedding_dimensions) values (?, 'staging', ?, ?, ?) returning id",
        (str(job.repository_id), revision, model, dimensions),
    ).fetchone()
    connection.execute(
        "update ingestion_job set version_id = ? where id = ?", (row["id"], str(job.id))
    )
    return int(row["id"])


def make_current(
    connection: sqlite3.Connection,
    repository_id: UUID,
    version_id: int,
    summary: VersionSummaryData,
    moment: datetime,
) -> None:
    """Switch to the new version and remove the previous one, in the caller's transaction."""

    stamp = format_time(moment)
    connection.execute(
        "update repository_version set status = 'current', indexed_at = ?, summary = ? "
        "where id = ?",
        (stamp, summary.model_dump_json(), version_id),
    )
    connection.execute(
        "update repository set current_version_id = ?, updated_at = ?, "
        # A ZIP is identified by the content that is published.
        "source_key = case source_type when 'zip' then "
        "(select revision from repository_version where id = ?) else source_key end "
        "where id = ?",
        (version_id, stamp, version_id, str(repository_id)),
    )
    connection.execute(
        "delete from repository_version where repository_id = ? and id != ?",
        (str(repository_id), version_id),
    )


def remove_staging_versions(
    connection: sqlite3.Connection, repository_id: UUID | None = None
) -> None:
    target = None if repository_id is None else str(repository_id)
    connection.execute(
        "delete from repository_version where status = 'staging' "
        "and (? is null or repository_id = ?)",
        (target, target),
    )


def running_jobs(connection: sqlite3.Connection) -> list[JobRecord]:
    rows = connection.execute("select * from ingestion_job where status = 'running'")
    return [job_from_row(row) for row in rows.fetchall()]


def queued_job_ids(connection: sqlite3.Connection) -> list[UUID]:
    rows = connection.execute("select id from ingestion_job where status = 'queued'")
    return [UUID(row["id"]) for row in rows.fetchall()]


def repositories_awaiting_deletion(connection: sqlite3.Connection) -> list[UUID]:
    rows = connection.execute("select id from repository where delete_requested_at is not null")
    return [UUID(row["id"]) for row in rows.fetchall()]
