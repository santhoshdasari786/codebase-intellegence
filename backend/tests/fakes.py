"""Stand-ins for outside services."""

import asyncio
import hashlib
import math
import re
from collections.abc import AsyncGenerator
from pathlib import Path

from app.core.errors import AppError
from app.jobs.stop import StopSignal
from app.providers.embeddings import EmbeddingResult
from app.providers.llm import (
    AnswerEvent,
    AnswerRequest,
    CitationMark,
    Completed,
    Rewrite,
    RewrittenQuestion,
    StopReason,
    TextDelta,
    Turn,
    Usage,
)
from app.providers.rerank import RerankResult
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
        if self.error is not None:
            raise self.error
        return EmbeddingResult(vectors=[fake_vector(text)], tokens=len(text) // 4)


def fake_vector(text: str) -> list[float]:
    vector = [0.0] * 1024
    for word in re.findall(r"[a-z0-9]+", text.lower()) or ["empty"]:
        vector[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % 1024] += 1.0
    length = math.sqrt(sum(value * value for value in vector))
    return [value / length for value in vector]


class FakeReranker:
    """Scores each document by the share of the query's words it holds."""

    model = "rerank-3"

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.error: Exception | None = None
        # Set to give every document this score.
        self.fixed: float | None = None

    async def rerank(self, query: str, documents: list[str]) -> RerankResult:
        self.calls.append((query, documents))
        if self.error is not None:
            raise self.error
        wanted = set(re.findall(r"[a-z0-9_]+", query.lower()))
        scores = [
            self.fixed
            if self.fixed is not None
            else len(wanted & set(re.findall(r"[a-z0-9_]+", text.lower()))) / max(len(wanted), 1)
            for text in documents
        ]
        return RerankResult(scores=scores, tokens=len(documents))


class FakeAnswerModel:
    """Writes the text and citations the test scripts."""

    provider = "subscription"

    def __init__(self) -> None:
        self.events: list[AnswerEvent] = []
        self.requests: list[AnswerRequest] = []
        self.rewrites: list[tuple[str, list[Turn], str]] = []
        self.rewritten: RewrittenQuestion | None = None
        self.error: Exception | None = None
        self.rewrite_error: Exception | None = None
        self.hold: asyncio.Event | None = None
        self.started = asyncio.Event()
        self.closed = 0
        self._cite_first: str | None = None

    def cite_first(self, text: str) -> None:
        """Say `text`, citing the first line of the first source that is sent."""

        self._cite_first = text

    def stop_citing(self) -> None:
        """Say only what `events` holds."""

        self._cite_first = None

    def say(
        self,
        text: str,
        *cites: tuple[str, int, int],
        stop: StopReason = "end",
    ) -> None:
        """One block of text followed by its citations."""

        self._cite_first = None
        self.events = [TextDelta(text=text)]
        self.events += [
            CitationMark(source=label, line_start=a, line_end=b, position=len(text))
            for label, a, b in cites
        ]
        self.events.append(
            Completed(
                stop_reason=stop,
                usage=Usage(model="claude-opus-5-5", input_tokens=1000, output_tokens=100),
            )
        )

    async def rewrite(self, system: str, history: list[Turn], question: str) -> Rewrite:
        self.rewrites.append((system, history, question))
        if self.rewrite_error is not None:
            raise self.rewrite_error
        return Rewrite(
            question=self.rewritten or RewrittenQuestion(query=question),
            usage=Usage(model="claude-opus-5-5", input_tokens=50, output_tokens=10),
        )

    async def stream(self, request: AnswerRequest) -> AsyncGenerator[AnswerEvent]:
        self.requests.append(request)
        if self._cite_first is not None:
            source = request.sources[0]
            text = self._cite_first
            self.say(text, (source.label, source.line_start, source.line_start))
            self._cite_first = text
        try:
            if self.error is not None:
                raise self.error
            for position, event in enumerate(self.events):
                yield event
                if position == 0:
                    self.started.set()
                    if self.hold is not None:
                        await self.hold.wait()
        finally:
            self.closed += 1
