"""Run one indexing job through its stages."""

import asyncio
import hashlib
import sqlite3
import time
from collections import Counter
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path

import structlog

from app.analysis.chunking import chunk_file, embedding_text
from app.analysis.repository import RepositoryAnalysis, analyse_files
from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings
from app.ingestion.discovery import DiscoveryLimits, discover, list_paths
from app.ingestion.suggestions import suggest_questions
from app.jobs.cleanup import remove_job_files, upload_path, work_path
from app.jobs.stop import JobStopped, StopSignal, run_unless_stopped
from app.providers.embeddings import EMBEDDING_DIMENSIONS, Embedder
from app.repositories.models import (
    IndexedFile,
    JobRecord,
    RepositoryRecord,
    SkipReason,
    Stage,
    VersionSummaryData,
)
from app.sources.archive import Extraction, extract_archive
from app.sources.archive_check import ArchiveLimits
from app.sources.github import RepositoryHost
from app.sources.github_url import parse_github_url
from app.storage import analysis as analysis_storage
from app.storage import chunks as chunk_storage
from app.storage import files as file_storage
from app.storage import jobs as job_storage
from app.storage import repositories as storage
from app.storage import versions as version_storage
from app.storage.database import Database
from app.storage.vectors import SqliteVectorIndex, VectorEntry

_BATCH_FILES = 100
_PROGRESS_EVERY = 25
_EMBED_BATCH = 64
_HASH_CHUNK = 1024 * 1024


def interrupted() -> AppError:
    return AppError(ErrorCode.INDEXING_INTERRUPTED)


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(_HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


class IngestionRunner:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        github: RepositoryHost,
        embedder: Embedder,
    ) -> None:
        self._database = database
        self._settings = settings
        self._github = github
        self._embedder = embedder
        self._vectors = SqliteVectorIndex()

    async def run(self, job: JobRecord, stop: StopSignal) -> None:
        """Index the job's repository, or record why that failed. Never raises for either."""

        context = {"trace_id": job.trace_id, "job": str(job.id)}
        with structlog.contextvars.bound_contextvars(repository=str(job.repository_id), **context):
            log = get_logger(__name__)
            started = time.monotonic()
            failure: AppError | None = None
            status = "cancelled"
            summary = VersionSummaryData()
            try:
                archive, revision = await self.fetch(job, stop)
                extraction = await self.extract(job, archive, stop)
                version = await self._create_version(job, revision)
                summary = await self.discover_files(job, version, extraction, stop)
                summary = await self.analyse(job, version, summary, stop)
                await self.chunk(job, version, stop)
                await self.embed(job, version, stop)
                await self.publish(job, version, summary, stop)
                status = "succeeded"
            except JobStopped as stopped:
                # A deleted repository needs no record; the delete removes it.
                if stopped.reason == "shutdown":
                    failure = interrupted()
            except AppError as error:
                failure = error
            except Exception:
                log.error("job.error", exc_info=True)
                failure = AppError(ErrorCode.INDEXING_FAILED)
            finally:
                # Temporary files hold unredacted content: remove them however this ends.
                await asyncio.to_thread(remove_job_files, self._settings.data_dir, job.id)
                if status != "succeeded":
                    await self._discard(job, failure)
            log.info(
                "job.finished",
                status="failed" if failure else status,
                error_code=failure.code.value if failure else None,
                files_indexed=summary.files_indexed,
                duration_ms=round((time.monotonic() - started) * 1000),
            )

    async def enter_stage(self, job: JobRecord, stage: Stage, total: int = 0) -> None:
        await self._database.write(
            lambda connection: job_storage.set_stage(connection, job.id, stage, total)
        )

    async def report_progress(self, job: JobRecord, done: int, total: int) -> None:
        await self._database.write(
            lambda connection: job_storage.set_progress(connection, job.id, done, total)
        )

    async def fetch(self, job: JobRecord, stop: StopSignal) -> tuple[Path, str]:
        """The archive to index and the revision it holds."""

        async with self._stage(job, "fetching", stop):
            repository = await self._repository(job)
            data_dir = self._settings.data_dir
            if repository.source_type == "zip":
                upload = upload_path(data_dir, job.id)
                if not upload.is_file():
                    raise AppError(
                        ErrorCode.INDEXING_FAILED,
                        "The upload is no longer available. Upload the file again.",
                    )
                return upload, await asyncio.to_thread(_hash_file, upload)
            source = parse_github_url(repository.source_url or "", repository.ref)
            commit = await run_unless_stopped(self._github.resolve(source), stop)
            archive = work_path(data_dir, job.id) / "source.zip"
            await run_unless_stopped(
                self._github.download(source, commit, archive, self._settings.max_zip_bytes, stop),
                stop,
            )
            return archive, commit

    async def extract(
        self, job: JobRecord, archive: Path, stop: StopSignal
    ) -> tuple[Path, list[str]]:
        async with self._stage(job, "extracting", stop):
            destination = work_path(self._settings.data_dir, job.id) / "files"
            limits = ArchiveLimits(
                max_files=self._settings.max_archive_files,
                max_extracted_bytes=self._settings.max_extracted_bytes,
                max_expansion_ratio=self._settings.max_expansion_ratio,
            )
            extraction: Extraction = await asyncio.to_thread(
                extract_archive, archive, destination, limits, stop
            )
            return destination, extraction.links

    async def discover_files(
        self,
        job: JobRecord,
        version: int,
        extraction: tuple[Path, list[str]],
        stop: StopSignal,
    ) -> VersionSummaryData:
        """Filter, redact and store the files, in batches."""

        root, links = extraction
        async with self._stage(job, "discovering", stop):
            total = len(await asyncio.to_thread(list_paths, root, links))
            await self.report_progress(job, 0, total)
            limits = DiscoveryLimits(
                max_file_bytes=self._settings.max_file_bytes,
                max_indexable_files=self._settings.max_indexable_files,
            )
            found = discover(root, links, limits, stop)
            languages: Counter[str] = Counter()
            skipped: Counter[SkipReason] = Counter()
            indexed = redactions = done = 0

            def next_batch() -> list[IndexedFile]:
                return list(islice(found, _BATCH_FILES))

            while batch := await asyncio.to_thread(next_batch):
                await self._database.write(
                    lambda connection, batch=batch: file_storage.insert_files(
                        connection, version, batch
                    )
                )
                for item in batch:
                    if item.skip_reason is not None:
                        skipped[item.skip_reason] += 1
                    else:
                        indexed += 1
                        redactions += item.redaction_count
                        languages[item.language or "unknown"] += 1
                done += len(batch)
                await self.report_progress(job, done, total)
                stop.check()
            return VersionSummaryData(
                languages=dict(languages),
                files_indexed=indexed,
                skipped=dict(skipped),
                redactions=redactions,
            )

    async def analyse(
        self, job: JobRecord, version: int, summary: VersionSummaryData, stop: StopSignal
    ) -> VersionSummaryData:
        """Symbols, endpoints, dependencies and imports. A file that fails is passed over."""

        async with self._stage(job, "analysing", stop):
            analysis = await asyncio.to_thread(self._analyse_version, job, version, stop)
            stop.check()
            await self._database.write(
                lambda connection: analysis_storage.save_analysis(connection, version, analysis)
            )
            return summary.model_copy(
                update={
                    "symbols": sum(len(found) for found in analysis.symbols.values()),
                    "endpoints": len(analysis.endpoints),
                    "dependencies": len(analysis.dependencies),
                    "parse_problems": analysis.parse_problems,
                    "suggested_questions": suggest_questions(analysis),
                }
            )

    async def chunk(self, job: JobRecord, version: int, stop: StopSignal) -> None:
        async with self._stage(job, "chunking", stop):
            await asyncio.to_thread(self._chunk_version, job, version, stop)

    def _chunk_version(self, job: JobRecord, version: int, stop: StopSignal) -> None:
        """Runs on a worker thread, with its own connections."""

        with self._database.connect() as connection:
            total = analysis_storage.count_indexed(connection, version)
            for done, file in enumerate(chunk_storage.files_to_chunk(connection, version), 1):
                stop.check()
                pieces = chunk_file(
                    language=file.language,
                    kind=file.kind,
                    content=file.content,
                    symbols=file.symbols,
                    parse_status=file.parse_status,
                )
                with self._database.transaction() as writer:
                    chunk_storage.insert_chunks(writer, version, file, pieces)
                    if done % _PROGRESS_EVERY == 0 or done == total:
                        job_storage.set_progress(writer, job.id, done, total)

    async def embed(self, job: JobRecord, version: int, stop: StopSignal) -> None:
        async with self._stage(job, "embedding", stop):
            total = await self._database.run(
                lambda connection: chunk_storage.count_chunks(connection, version)
            )
            await self.report_progress(job, 0, total)
            done = tokens = last = 0
            while batch := await self._database.run(
                lambda connection, after=last: chunk_storage.chunks_after(
                    connection, version, after, _EMBED_BATCH
                )
            ):
                texts = [embedding_text(item.path, item.chunk) for item in batch]
                result = await run_unless_stopped(self._embedder.embed_documents(texts), stop)
                entries = [
                    VectorEntry(
                        chunk_id=item.id,
                        version_id=version,
                        language=item.chunk.language,
                        file_kind=item.chunk.file_kind,
                        symbol_kind=item.chunk.symbol_kind or "",
                        embedding=vector,
                    )
                    for item, vector in zip(batch, result.vectors, strict=True)
                ]
                await self._database.write(
                    lambda connection, entries=entries: self._vectors.add(connection, entries)
                )
                done += len(batch)
                tokens += result.tokens
                last = batch[-1].id
                await self.report_progress(job, done, total)
            get_logger(__name__).info(
                "job.embedded", pieces=done, tokens=tokens, model=self._embedder.model
            )

    def _analyse_version(
        self, job: JobRecord, version: int, stop: StopSignal
    ) -> RepositoryAnalysis:
        """Runs on a worker thread, with its own connections."""

        with self._database.connect() as connection:
            total = analysis_storage.count_indexed(connection, version)

        def progress(done: int) -> None:
            stop.check()
            if done % _PROGRESS_EVERY == 0 or done == total:
                with self._database.transaction() as writer:
                    job_storage.set_progress(writer, job.id, done, total)

        with self._database.connect() as connection:
            files = analysis_storage.source_files(connection, version)
            return analyse_files(files, progress)

    async def publish(
        self, job: JobRecord, version: int, summary: VersionSummaryData, stop: StopSignal
    ) -> None:
        async with self._stage(job, "publishing", stop):

            def switch(connection: sqlite3.Connection) -> None:
                now = datetime.now(UTC)
                if not job_storage.succeed(connection, job.id, now):
                    raise JobStopped("delete")
                repository = storage.get_repository(connection, job.repository_id)
                if repository is not None and repository.source_type == "zip":
                    self._refuse_taken_source(connection, repository, version)
                version_storage.publish(connection, job.repository_id, version, summary, now)

            await self._database.write(switch)

    @staticmethod
    def _refuse_taken_source(
        connection: sqlite3.Connection, repository: RepositoryRecord, version: int
    ) -> None:
        row = connection.execute(
            "select other.id from repository as other join repository_version "
            "on repository_version.id = ? where other.source_key = repository_version.revision "
            "and other.id != ?",
            (version, str(repository.id)),
        ).fetchone()
        if row is not None:
            raise AppError(
                ErrorCode.DUPLICATE_REPOSITORY,
                "This file has meanwhile been added as another repository.",
                details={"repository_id": row["id"]},
            )

    @asynccontextmanager
    async def _stage(self, job: JobRecord, stage: Stage, stop: StopSignal) -> AsyncGenerator[None]:
        stop.check()
        started = time.monotonic()
        await self.enter_stage(job, stage)
        yield
        get_logger(__name__).info(
            "job.stage", stage=stage, duration_ms=round((time.monotonic() - started) * 1000)
        )

    async def _repository(self, job: JobRecord) -> RepositoryRecord:
        repository = await self._database.run(
            lambda connection: storage.get_repository(connection, job.repository_id)
        )
        if repository is None:
            raise JobStopped("delete")
        return repository

    async def _create_version(self, job: JobRecord, revision: str) -> int:
        return await self._database.write(
            lambda connection: version_storage.create_staging_version(
                connection, job, revision, self._embedder.model, EMBEDDING_DIMENSIONS
            )
        )

    async def _discard(self, job: JobRecord, failure: AppError | None) -> None:
        """Remove the unpublished version and record the failure, in one transaction."""

        def write(connection: sqlite3.Connection) -> None:
            version_storage.remove_staging_versions(connection, job.repository_id)
            if failure is not None:
                job_storage.fail(connection, job.id, failure, datetime.now(UTC))

        await self._database.write(write)
