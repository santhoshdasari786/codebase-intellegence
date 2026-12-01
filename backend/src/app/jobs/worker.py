"""One job at a time, taken from the jobs table. See decision 0006."""

import asyncio
import contextlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from app.core.logging import get_logger
from app.core.settings import Settings
from app.ingestion.runner import IngestionRunner
from app.jobs.recovery import recover
from app.jobs.stop import StopSignal
from app.repositories.models import JobRecord
from app.storage import jobs as job_storage
from app.storage.database import Database

POLL_SECONDS = 5.0
ERROR_PAUSE_SECONDS = 5.0


@dataclass
class _Running:
    job: JobRecord
    stop: StopSignal
    done: asyncio.Event = field(default_factory=asyncio.Event)


class JobWorker:
    def __init__(self, database: Database, settings: Settings, runner: IngestionRunner) -> None:
        self._database = database
        self._settings = settings
        self._runner = runner
        self._wake = asyncio.Event()
        # Held while a job is taken, so a delete cannot miss one that is starting.
        self._claiming = asyncio.Lock()
        self._running: _Running | None = None
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    def start(self) -> None:
        self._stopping = False
        self._task = asyncio.create_task(self._loop())

    def notify(self) -> None:
        self._wake.set()

    async def run_next(self) -> bool:
        """Run the oldest queued job. False if there was none."""

        async with self._claiming:
            if self._stopping:
                return False
            job = await self._database.write(
                lambda connection: job_storage.claim_next(connection, datetime.now(UTC))
            )
            if job is None:
                return False
            running = _Running(job, StopSignal())
            self._running = running
        if self._stopping:
            running.stop.request("shutdown")
        try:
            await self._runner.run(job, running.stop)
        finally:
            self._running = None
            running.done.set()
        return True

    async def stop_repository(self, repository_id: UUID) -> None:
        """Stop the repository's running job, if any, and wait until it has ended."""

        async with self._claiming:
            running = self._running
        if running is not None and running.job.repository_id == repository_id:
            running.stop.request("delete")
            await running.done.wait()

    async def shutdown(self) -> None:
        """Mark the running job interrupted and take no more."""

        self._stopping = True
        self._wake.set()
        running = self._running
        if running is not None:
            running.stop.request("shutdown")
            await running.done.wait()
        if self._task is not None:
            await self._task
            self._task = None

    async def recover(self) -> None:
        """At startup, tidy up after whatever the last run left unfinished."""

        await recover(self._database, self._settings)

    async def _loop(self) -> None:
        while not self._stopping:
            try:
                self._wake.clear()
                if not await self.run_next():
                    await self._sleep(POLL_SECONDS)
            except Exception:
                get_logger(__name__).error("worker.error", exc_info=True)
                await self._sleep(ERROR_PAUSE_SECONDS)

    async def _sleep(self, seconds: float) -> None:
        if not self._stopping:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), seconds)
