"""SQL for running jobs. Callers own the transaction."""

import json
import sqlite3
from datetime import datetime
from uuid import UUID

from app.core.errors import AppError
from app.repositories.models import JobRecord, Stage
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


def running_jobs(connection: sqlite3.Connection) -> list[JobRecord]:
    rows = connection.execute("select * from ingestion_job where status = 'running'")
    return [job_from_row(row) for row in rows.fetchall()]


def queued_job_ids(connection: sqlite3.Connection) -> list[UUID]:
    rows = connection.execute("select id from ingestion_job where status = 'queued'")
    return [UUID(row["id"]) for row in rows.fetchall()]


def repositories_awaiting_deletion(connection: sqlite3.Connection) -> list[UUID]:
    rows = connection.execute("select id from repository where delete_requested_at is not null")
    return [UUID(row["id"]) for row in rows.fetchall()]
