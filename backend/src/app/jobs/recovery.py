"""At startup, tidy up after whatever the last run left unfinished."""

import asyncio
import sqlite3
from datetime import UTC, datetime
from uuid import UUID

from app.core.logging import get_logger
from app.core.settings import Settings
from app.ingestion.runner import interrupted
from app.jobs.cleanup import remove_job_files, remove_leftovers
from app.storage import conversations as conversation_storage
from app.storage import jobs as job_storage
from app.storage import repositories as storage
from app.storage import versions as version_storage
from app.storage.database import Database


async def recover(database: Database, settings: Settings) -> None:
    """Fail interrupted jobs, stop waiting questions and finish requested deletions."""

    def tidy(connection: sqlite3.Connection) -> tuple[list[UUID], dict[UUID, list[UUID]]]:
        log = get_logger(__name__)
        now = datetime.now(UTC)
        for job in job_storage.running_jobs(connection):
            job_storage.fail(connection, job.id, interrupted(), now)
            log.info(
                "job.finished",
                job=str(job.id),
                trace_id=job.trace_id,
                status="failed",
                error_code="indexing_interrupted",
            )
        if stopped := conversation_storage.stop_pending_questions(connection):
            log.info("question.recovered", stopped=stopped)
        version_storage.remove_staging_versions(connection)
        deletions = {
            repository: storage.job_ids(connection, repository)
            for repository in job_storage.repositories_awaiting_deletion(connection)
        }
        return job_storage.queued_job_ids(connection), deletions

    queued, deletions = await database.write(tidy)
    for repository_id, jobs in deletions.items():
        for job_id in jobs:
            await asyncio.to_thread(remove_job_files, settings.data_dir, job_id)
        await database.write(
            lambda connection, repository=repository_id: version_storage.delete_repository(
                connection, repository
            )
        )
    await asyncio.to_thread(remove_leftovers, settings.data_dir, queued)
    await asyncio.to_thread(database.checkpoint)
