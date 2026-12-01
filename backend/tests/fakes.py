"""Stand-ins for outside services."""

import asyncio
import hashlib
import math
import re
from pathlib import Path

from app.core.errors import AppError
from app.jobs.stop import StopSignal
from app.providers.embeddings import EmbeddingResult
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


class FakeEmbedder:
    """Deterministic vectors from the words of a text, so similar texts are close."""

    def __init__(self, model: str = "voyage-code-4") -> None:
        self.model = model
        self.batches: list[list[str]] = []
        self.error: Exception | None = None
        self.hold: asyncio.Event | None = None
        self.started = asyncio.Event()

    async def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        self.batches.append(texts)
        self.started.set()
        if self.hold is not None:
            await self.hold.wait()
        if self.error is not None:
            raise self.error
        return EmbeddingResult(
            vectors=[fake_vector(text) for text in texts],
            tokens=sum(len(text) // 4 for text in texts),
        )

    async def embed_query(self, text: str) -> EmbeddingResult:
        return EmbeddingResult(vectors=[fake_vector(text)], tokens=len(text) // 4)


def fake_vector(text: str) -> list[float]:
    vector = [0.0] * 1024
    for word in re.findall(r"[a-z0-9]+", text.lower()) or ["empty"]:
        vector[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % 1024] += 1.0
    length = math.sqrt(sum(value * value for value in vector))
    return [value / length for value in vector]
