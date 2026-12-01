"""Turn text into vectors with Voyage, behind an interface tests can stand in for.

Only redacted text reaches this module, because secrets are removed before storage.
"""

import asyncio
from collections.abc import Iterator
from typing import Protocol, cast

from pydantic import BaseModel, ConfigDict

from app.core.settings import Settings
from app.providers.voyage import Sleep, not_configured, unavailable, voyage_client, with_retries

EMBEDDING_DIMENSIONS = 1024
# Well inside the service's limits of texts and tokens per request.
MAX_BATCH_TEXTS = 128
MAX_BATCH_CHARS = 200_000


class EmbeddingResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    vectors: list[list[float]]
    tokens: int


class Embedder(Protocol):
    @property
    def model(self) -> str: ...

    async def embed_documents(self, texts: list[str]) -> EmbeddingResult: ...

    async def embed_query(self, text: str) -> EmbeddingResult: ...


class _Answer(Protocol):
    @property
    def embeddings(self) -> list[list[float]]: ...

    @property
    def total_tokens(self) -> int: ...


class VoyageClient(Protocol):
    async def embed(
        self, texts: list[str], model: str, input_type: str, output_dimension: int
    ) -> _Answer: ...


def _batches(texts: list[str]) -> Iterator[list[str]]:
    batch: list[str] = []
    size = 0
    for text in texts:
        if batch and (len(batch) >= MAX_BATCH_TEXTS or size + len(text) > MAX_BATCH_CHARS):
            yield batch
            batch, size = [], 0
        batch.append(text)
        size += len(text)
    if batch:
        yield batch


class VoyageEmbedder:
    def __init__(
        self,
        model: str,
        client: VoyageClient | None,
        *,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._model = model
        self._client = client
        self._sleep = sleep

    @classmethod
    def from_settings(cls, settings: Settings) -> "VoyageEmbedder":
        client = cast("VoyageClient | None", voyage_client(settings))
        return cls(settings.embedding_model, client)

    @property
    def model(self) -> str:
        return self._model

    @property
    def configured(self) -> bool:
        return self._client is not None

    async def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        return await self._embed(texts, "document")

    async def embed_query(self, text: str) -> EmbeddingResult:
        return await self._embed([text], "query")

    async def _embed(self, texts: list[str], input_type: str) -> EmbeddingResult:
        vectors: list[list[float]] = []
        tokens = 0
        for batch in _batches(texts):
            answer = await self._call(batch, input_type)
            if len(answer.embeddings) != len(batch) or any(
                len(vector) != EMBEDDING_DIMENSIONS for vector in answer.embeddings
            ):
                raise unavailable("it sent an unexpected answer")
            vectors.extend(answer.embeddings)
            tokens += answer.total_tokens
        return EmbeddingResult(vectors=vectors, tokens=tokens)

    async def _call(self, batch: list[str], input_type: str) -> _Answer:
        client = self._client
        if client is None:
            raise not_configured()
        return await with_retries(
            lambda: client.embed(
                batch,
                model=self._model,
                input_type=input_type,
                output_dimension=EMBEDDING_DIMENSIONS,
            ),
            self._sleep,
        )
