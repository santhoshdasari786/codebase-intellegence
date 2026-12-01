"""Add, find, list and delete repositories."""

import asyncio
import base64
import binascii
import sqlite3
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import TypeAdapter, ValidationError

from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings
from app.jobs.cleanup import remove_job_files, upload_path
from app.jobs.stop import JobControl
from app.repositories.models import (
    JobKind,
    JobRecord,
    RepositoryDetail,
    RepositoryPage,
    RepositoryRecord,
    SkippedFilePage,
    SkipReason,
    SourceType,
)
from app.sources.archive_check import ArchiveLimits, check_archive
from app.sources.github import RepositoryHost
from app.sources.github_url import parse_github_url
from app.sources.zip import ReceivedZip, Upload, receive_zip, zip_repository_name
from app.storage import files as file_storage
from app.storage import repositories as storage
from app.storage.database import Database

_CURSOR = TypeAdapter(tuple[str, str])
_PATH_CURSOR = TypeAdapter(str)


def _bad_cursor() -> AppError:
    return AppError(
        ErrorCode.INVALID_REQUEST,
        "The page cursor is not valid.",
        details={"field": "cursor"},
    )


def _decode[T](cursor: str, adapter: TypeAdapter[T]) -> T:
    try:
        return adapter.validate_json(base64.b64decode(cursor, altchars=b"-_", validate=True))
    except (binascii.Error, ValueError, ValidationError) as error:
        raise _bad_cursor() from error


def _encode_cursor(repository: RepositoryRecord) -> str:
    position = (storage.format_time(repository.created_at), str(repository.id))
    return base64.urlsafe_b64encode(_CURSOR.dump_json(position)).decode("ascii")


class RepositoryService:
    def __init__(
        self, database: Database, settings: Settings, github: RepositoryHost, jobs: JobControl
    ) -> None:
        self._database = database
        self._settings = settings
        self._github = github
        self._jobs = jobs

    async def create_github(self, url: str, ref: str | None) -> RepositoryDetail:
        source = parse_github_url(url, ref)
        existing = await self._database.run(
            lambda connection: storage.find_by_source(connection, source.source_key)
        )
        if existing is not None and existing.delete_requested_at is None:
            raise AppError(
                ErrorCode.DUPLICATE_REPOSITORY, details={"repository_id": str(existing.id)}
            )
        # A missing, private or rate limited source is reported before anything is stored.
        await self._github.resolve(source)
        return await self._create(
            uuid4(),
            name=source.name,
            source_type="github",
            source_key=source.source_key,
            source_url=source.url,
            ref=source.ref,
        )

    async def create_zip(self, upload: Upload, name: str | None) -> RepositoryDetail:
        """Store the upload and create the repository, or leave nothing behind."""

        repository_name = zip_repository_name(upload.filename, name)
        job_id = uuid4()
        created = False
        try:
            received = await self._store_upload(upload, job_id)
            detail = await self._create(
                job_id, name=repository_name, source_type="zip", source_key=received.sha256
            )
            created = True
            return detail
        finally:
            if not created:
                remove_job_files(self._settings.data_dir, job_id)

    async def reindex_github(self, repository_id: UUID) -> RepositoryDetail:
        """Queue a new run for a GitHub repository, keeping what is published."""

        detail = await self._reindexable(repository_id, "github")
        repository = detail.repository
        await self._github.resolve(parse_github_url(repository.source_url or "", repository.ref))
        return await self._queue_reindex(repository_id, uuid4())

    async def reindex_zip(self, repository_id: UUID, upload: Upload) -> RepositoryDetail:
        await self._reindexable(repository_id, "zip")
        job_id = uuid4()
        created = False
        try:
            received = await self._store_upload(upload, job_id)
            detail = await self._queue_reindex(repository_id, job_id, received.sha256)
            created = True
            return detail
        finally:
            if not created:
                remove_job_files(self._settings.data_dir, job_id)

    async def skipped_files(
        self,
        repository_id: UUID,
        reason: SkipReason | None,
        cursor: str | None,
        limit: int,
    ) -> SkippedFilePage:
        after = None if cursor is None else _decode(cursor, _PATH_CURSOR)
        version = (await self.get(repository_id)).current_version
        if version is None:
            raise AppError(ErrorCode.REPOSITORY_NOT_READY)
        found = await self._database.run(
            lambda connection: file_storage.skipped_files(
                connection, version.id, reason, after, limit + 1
            )
        )
        shown = found[:limit]
        next_cursor = None
        if len(found) > limit:
            position = _PATH_CURSOR.dump_json(shown[-1].path)
            next_cursor = base64.urlsafe_b64encode(position).decode("ascii")
        return SkippedFilePage(items=shown, next_cursor=next_cursor)

    async def get(self, repository_id: UUID) -> RepositoryDetail:
        def read(connection: sqlite3.Connection) -> RepositoryDetail:
            repository = storage.get_repository(connection, repository_id)
            if repository is None or repository.delete_requested_at is not None:
                raise AppError(ErrorCode.NOT_FOUND, "That repository does not exist.")
            return storage.detail(connection, repository)

        return await self._database.run(read)

    async def list_page(self, cursor: str | None, limit: int) -> RepositoryPage:
        after = None if cursor is None else _decode(cursor, _CURSOR)

        def read(connection: sqlite3.Connection) -> RepositoryPage:
            # One extra row shows whether another page follows.
            found = storage.list_repositories(connection, after, limit + 1)
            shown = found[:limit]
            return RepositoryPage(
                items=[storage.detail(connection, repository) for repository in shown],
                next_cursor=_encode_cursor(shown[-1]) if len(found) > limit else None,
            )

        return await self._database.run(read)

    async def delete(self, repository_id: UUID) -> None:
        """Hide the repository, remove its temporary files, then remove all its rows.

        If this stops part way, the repository stays marked and asking again finishes it.
        """

        def mark(connection: sqlite3.Connection) -> list[UUID]:
            if storage.get_repository(connection, repository_id) is None:
                raise AppError(ErrorCode.NOT_FOUND, "That repository does not exist.")
            storage.request_deletion(connection, repository_id, datetime.now(UTC))
            return storage.job_ids(connection, repository_id)

        jobs = await self._database.write(mark)
        # A running job must have ended before its files and rows are removed.
        await self._jobs.stop_repository(repository_id)
        for job_id in jobs:
            await asyncio.to_thread(remove_job_files, self._settings.data_dir, job_id)
        await self._database.write(
            lambda connection: storage.delete_repository(connection, repository_id)
        )
        get_logger(__name__).info("repository.deleted", repository=str(repository_id))

    async def _create(
        self,
        job_id: UUID,
        *,
        name: str,
        source_type: SourceType,
        source_key: str,
        source_url: str | None = None,
        ref: str | None = None,
    ) -> RepositoryDetail:
        now = datetime.now(UTC)
        repository = RepositoryRecord(
            id=uuid4(),
            name=name,
            source_type=source_type,
            source_key=source_key,
            source_url=source_url,
            ref=ref,
            created_at=now,
            updated_at=now,
        )
        job = JobRecord(
            id=job_id,
            repository_id=repository.id,
            kind="index",
            status="queued",
            trace_id=uuid4().hex,
            created_at=now,
        )

        def insert(connection: sqlite3.Connection) -> UUID | None:
            """Insert, or return a repository whose unfinished deletion is in the way."""

            # The write lock makes the duplicate check and the insert one step.
            existing = storage.find_by_source(connection, source_key)
            if existing is None:
                storage.insert_repository(connection, repository)
                storage.insert_job(connection, job)
                return None
            if existing.delete_requested_at is not None:
                return existing.id
            raise AppError(
                ErrorCode.DUPLICATE_REPOSITORY, details={"repository_id": str(existing.id)}
            )

        while (leftover := await self._database.write(insert)) is not None:
            await self.delete(leftover)
        get_logger(__name__).info(
            "repository.created",
            repository=str(repository.id),
            job=str(job.id),
            source_type=source_type,
        )
        self._jobs.notify()
        return RepositoryDetail(repository=repository, latest_job=job)

    async def _store_upload(self, upload: Upload, job_id: UUID) -> ReceivedZip:
        """Receive and check an upload. The caller removes the files if anything fails."""

        stored = upload_path(self._settings.data_dir, job_id)
        partial = stored.with_name(f"{stored.name}.part")
        received = await receive_zip(upload, partial, self._settings.max_zip_bytes)
        await asyncio.to_thread(check_archive, partial, self._archive_limits())
        partial.rename(stored)
        return received

    async def _reindexable(self, repository_id: UUID, source_type: SourceType) -> RepositoryDetail:
        detail = await self.get(repository_id)
        if detail.repository.source_type != source_type:
            kind = "a GitHub link" if source_type == "github" else "a ZIP file"
            raise AppError(ErrorCode.INVALID_REQUEST, f"This repository was not added from {kind}.")
        job = detail.latest_job
        if job is not None and job.status in ("queued", "running"):
            raise AppError(ErrorCode.JOB_IN_PROGRESS)
        return detail

    async def _queue_reindex(
        self, repository_id: UUID, job_id: UUID, upload_hash: str | None = None
    ) -> RepositoryDetail:
        kind: JobKind = "reindex"
        job = JobRecord(
            id=job_id,
            repository_id=repository_id,
            kind=kind,
            status="queued",
            trace_id=uuid4().hex,
            created_at=datetime.now(UTC),
        )

        def insert(connection: sqlite3.Connection) -> None:
            repository = storage.get_repository(connection, repository_id)
            if repository is None or repository.delete_requested_at is not None:
                raise AppError(ErrorCode.NOT_FOUND, "That repository does not exist.")
            if upload_hash is not None:
                other = storage.find_by_source(connection, upload_hash)
                if other is not None and other.id != repository_id:
                    raise AppError(
                        ErrorCode.DUPLICATE_REPOSITORY,
                        "That file belongs to another repository.",
                        details={"repository_id": str(other.id)},
                    )
            try:
                storage.insert_job(connection, job)
            except sqlite3.IntegrityError as error:
                raise AppError(ErrorCode.JOB_IN_PROGRESS) from error

        await self._database.write(insert)
        get_logger(__name__).info(
            "repository.reindex_queued", repository=str(repository_id), job=str(job_id)
        )
        self._jobs.notify()
        return await self.get(repository_id)

    def _archive_limits(self) -> ArchiveLimits:
        return ArchiveLimits(
            max_files=self._settings.max_archive_files,
            max_extracted_bytes=self._settings.max_extracted_bytes,
            max_expansion_ratio=self._settings.max_expansion_ratio,
        )
