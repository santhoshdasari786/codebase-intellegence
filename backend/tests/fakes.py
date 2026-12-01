"""Stand-ins for outside services."""

import asyncio
from pathlib import Path

from app.core.errors import AppError
from app.jobs.stop import StopSignal
from app.sources.github_url import GitHubSource


class FakeGitHub:
    """Answers like GitHub from values set by the test."""

    def __init__(self, archive: bytes = b"", commit: str = "c" * 40) -> None:
        self.archive = archive
        self.commit = commit
        self.resolve_error: AppError | None = None
        self.download_error: Exception | None = None
        self.resolved: list[GitHubSource] = []
        self.downloads = 0
        # Set to make a download wait, so a test can act while a job runs.
        self.hold: asyncio.Event | None = None
        self.started = asyncio.Event()

    async def resolve(self, source: GitHubSource) -> str:
        self.resolved.append(source)
        if self.resolve_error is not None:
            raise self.resolve_error
        return self.commit

    async def download(
        self,
        source: GitHubSource,
        commit: str,
        destination: Path,
        max_bytes: int,
        stop: StopSignal,
    ) -> None:
        self.downloads += 1
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(self.archive[:10])
        self.started.set()
        if self.hold is not None:
            while not self.hold.is_set():
                stop.check()
                await asyncio.sleep(0.01)
        stop.check()
        if self.download_error is not None:
            raise self.download_error
        destination.write_bytes(self.archive)
