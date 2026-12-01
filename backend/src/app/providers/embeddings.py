"""Turn text into vectors with Voyage, behind an interface tests can stand in for.

Only redacted text reaches this module, because secrets are removed before storage.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from typing import Protocol, cast

import voyageai
from pydantic import BaseModel, ConfigDict
from voyageai import error as voyage_error

from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings

EMBEDDING_DIMENSIONS = 1024
# Well inside the service's limits of texts and tokens per request.
MAX_BATCH_TEXTS = 128
MAX_BATCH_CHARS = 200_000
RETRY_WAITS = (1.0, 4.0, 16.0)

_PASSING = (
    voyage_error.RateLimitError,
    voyage_error.ServiceUnavailableError,
    voyage_error.ServerError,
    voyage_error.Timeout,
    voyage_error.APIConnectionError,
    voyage_error.TryAgain,
    TimeoutError,
)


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


def _unavailable(reason: str) -> AppError:
    # The service's own message is left out: it can repeat the text that was sent.
    return AppError(
        ErrorCode.SEARCH_SERVICE_UNAVAILABLE, f"The search service is unavailable: {reason}."
    )


class VoyageEmbedder:
    def __init__(
        self,
        model: str,
        client: VoyageClient | None,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._model = model
        self._client = client
        self._sleep = sleep

    @classmethod
    def from_settings(cls, settings: Settings) -> "VoyageEmbedder":
        client = None
        if settings.voyage_apikey is not None:
            built = voyageai.AsyncClient(  # pyright: ignore[reportPrivateImportUsage]
                api_key=settings.voyage_apikey.get_secret_value(),
                base_url=settings.voyage_base_url,
                timeout=settings.search_timeout_seconds,
                # Retries are done here, so each one is logged.
                max_retries=0,
            )
            client = cast("VoyageClient", built)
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
                raise _unavailable("it sent an unexpected answer")
            vectors.extend(answer.embeddings)
            tokens += answer.total_tokens
        return EmbeddingResult(vectors=vectors, tokens=tokens)

    async def _call(self, batch: list[str], input_type: str) -> _Answer:
        if self._client is None:
            raise AppError(
                ErrorCode.NOT_CONFIGURED,
                "Search is not set up: set VOYAGE_APIKEY and try again.",
            )
        log = get_logger(__name__)
        for attempt in range(len(RETRY_WAITS) + 1):
            try:
                return await self._client.embed(
                    batch,
                    model=self._model,
                    input_type=input_type,
                    output_dimension=EMBEDDING_DIMENSIONS,
                )
            except _PASSING as error:
                if attempt == len(RETRY_WAITS):
                    raise _unavailable("it kept failing") from error
                wait = RETRY_WAITS[attempt]
                log.warning(
                    "provider.retry",
                    service="voyage",
                    attempt=attempt + 1,
                    wait=wait,
                    error=type(error).__name__,
                )
                await self._sleep(wait)
            except voyage_error.AuthenticationError as error:
                raise _unavailable("it refused the API key") from error
            except Exception as error:
                log.error("provider.failed", service="voyage", error=type(error).__name__)
                raise _unavailable("the request failed") from error
        raise AssertionError("unreachable")
