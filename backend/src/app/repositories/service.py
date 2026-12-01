"""Add, find, list and delete repositories."""

import asyncio
import base64
import binascii
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import TypeAdapter, ValidationError

from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings
from app.repositories.models import (
    JobRecord,
    RepositoryDetail,
    RepositoryPage,
    RepositoryRecord,
    SourceType,
)
from app.sources.archive_check import ArchiveLimits, check_archive
from app.sources.github_url import parse_github_url
from app.sources.zip import Upload, receive_zip, zip_repository_name
from app.storage import repositories as storage
from app.storage.database import Database

_CURSOR = TypeAdapter(tuple[str, str])


def _encode_cursor(repository: RepositoryRecord) -> str:
    position = (storage.format_time(repository.created_at), str(repository.id))
    return base64.urlsafe_b64encode(_CURSOR.dump_json(position)).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[str, str]:
    try:
        return _CURSOR.validate_json(base64.b64decode(cursor, altchars=b"-_", validate=True))
    except (binascii.Error, ValueError, ValidationError) as error:
        raise AppError(
            ErrorCode.INVALID_REQUEST,
            "The page cursor is not valid.",
            details={"field": "cursor"},
        ) from error


class RepositoryService:
    def __init__(self, database: Database, settings: Settings) -> None:
        self._database = database
        self._settings = settings
        self._uploads = settings.data_dir / "uploads"
        self._work = settings.data_dir / "work"

    async def create_github(self, url: str, ref: str | None) -> RepositoryDetail:
        source = parse_github_url(url, ref)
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
        partial = self._uploads / f"{job_id}.zip.part"
        stored = self._uploads / f"{job_id}.zip"
        created = False
        try:
            received = await receive_zip(upload, partial, self._settings.max_zip_bytes)
            await asyncio.to_thread(check_archive, partial, self._archive_limits())
            partial.rename(stored)
            detail = await self._create(
                job_id,
                name=repository_name,
                source_type="zip",
                source_key=received.sha256,
            )
            created = True
            return detail
        finally:
            if not created:
                partial.unlink(missing_ok=True)
                stored.unlink(missing_ok=True)

    async def get(self, repository_id: UUID) -> RepositoryDetail:
        def read(connection: sqlite3.Connection) -> RepositoryDetail:
            repository = storage.get_repository(connection, repository_id)
            if repository is None or repository.delete_requested_at is not None:
                raise AppError(ErrorCode.NOT_FOUND, "That repository does not exist.")
            return storage.detail(connection, repository)

        return await self._database.run(read)

    async def list_page(self, cursor: str | None, limit: int) -> RepositoryPage:
        after = None if cursor is None else _decode_cursor(cursor)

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
        await asyncio.to_thread(self._remove_files, jobs)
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
        return RepositoryDetail(repository=repository, latest_job=job)

    def _archive_limits(self) -> ArchiveLimits:
        return ArchiveLimits(
            max_files=self._settings.max_archive_files,
            max_extracted_bytes=self._settings.max_extracted_bytes,
            max_expansion_ratio=self._settings.max_expansion_ratio,
        )

    def _remove_files(self, jobs: list[UUID]) -> None:
        for job_id in jobs:
            for upload in (f"{job_id}.zip", f"{job_id}.zip.part"):
                (self._uploads / upload).unlink(missing_ok=True)
            folder: Path = self._work / str(job_id)
            if folder.exists():
                shutil.rmtree(folder)
