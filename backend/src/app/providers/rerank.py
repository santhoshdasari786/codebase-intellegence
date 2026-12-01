"""Score pieces against a question with Voyage, behind an interface tests can replace."""

import asyncio
from typing import Protocol, cast

from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings
from app.providers.voyage import Sleep, not_configured, unavailable, voyage_client, with_retries


class RerankResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # One score for each document, in the order given; None when nothing scored them.
    scores: list[float] | None
    tokens: int = 0


class Reranker(Protocol):
    @property
    def model(self) -> str: ...

    async def rerank(self, query: str, documents: list[str]) -> RerankResult: ...


class _Scored(Protocol):
    @property
    def index(self) -> int: ...

    @property
    def relevance_score(self) -> float: ...


class _Answer(Protocol):
    @property
    def results(self) -> list[_Scored]: ...

    @property
    def total_tokens(self) -> int: ...


class RerankClient(Protocol):
    async def rerank(self, query: str, documents: list[str], model: str) -> _Answer: ...


class PassThroughReranker:
    """Used when reranking is turned off: the order from search is kept."""

    model = ""

    async def rerank(self, query: str, documents: list[str]) -> RerankResult:
        return RerankResult(scores=None)


class VoyageReranker:
    def __init__(
        self, model: str, client: RerankClient | None, *, sleep: Sleep = asyncio.sleep
    ) -> None:
        self._model = model
        self._client = client
        self._sleep = sleep

    @classmethod
    def from_settings(cls, settings: Settings) -> "Reranker":
        if not settings.rerank_enabled:
            return PassThroughReranker()
        client = cast("RerankClient | None", voyage_client(settings))
        return cls(settings.rerank_model, client)

    @property
    def model(self) -> str:
        return self._model

    async def rerank(self, query: str, documents: list[str]) -> RerankResult:
        if not documents:
            return RerankResult(scores=[])
        client = self._client
        if client is None:
            raise not_configured()
        answer = await with_retries(
            lambda: client.rerank(query, documents, model=self._model), self._sleep
        )
        scores: list[float | None] = [None] * len(documents)
        for item in answer.results:
            if 0 <= item.index < len(documents):
                scores[item.index] = item.relevance_score
        found = [score for score in scores if score is not None]
        if len(found) != len(documents):
            raise unavailable("it sent an unexpected answer")
        return RerankResult(scores=found, tokens=answer.total_tokens)
