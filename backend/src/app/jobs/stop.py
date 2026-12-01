"""Asking a running job to stop, because its repository is deleted or the app is closing."""

import asyncio
import contextlib
import threading
from collections.abc import Coroutine
from typing import Literal, Protocol
from uuid import UUID

StopReason = Literal["delete", "shutdown"]
_CHECK_SECONDS = 0.1


class JobStopped(Exception):
    def __init__(self, reason: StopReason) -> None:
        super().__init__(reason)
        self.reason: StopReason = reason


class StopSignal:
    """Safe to read from worker threads. Long loops call `check` between steps."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._reason: StopReason = "shutdown"

    def request(self, reason: StopReason) -> None:
        if not self._event.is_set():
            self._reason = reason
            self._event.set()

    def check(self) -> None:
        if self._event.is_set():
            raise JobStopped(self._reason)


async def run_unless_stopped[T](work: Coroutine[object, object, T], stop: StopSignal) -> T:
    """Await network work, cancelling it as soon as a stop is requested."""

    task = asyncio.ensure_future(work)
    try:
        while not task.done():
            stop.check()
            await asyncio.wait({task}, timeout=_CHECK_SECONDS)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


class JobControl(Protocol):
    """What the repository service needs from the job worker."""

    def notify(self) -> None: ...

    async def stop_repository(self, repository_id: UUID) -> None: ...


class NoJobs:
    """Stands in where nothing runs jobs."""

    def notify(self) -> None:
        return None

    async def stop_repository(self, repository_id: UUID) -> None:
        return None
