from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from voyageai import error as voyage_error

from app.core.errors import AppError, ErrorCode
from app.providers.embeddings import MAX_BATCH_CHARS, MAX_BATCH_TEXTS, VoyageEmbedder

DIMENSIONS = 1024


@dataclass
class Answer:
    embeddings: list[list[float]]
    total_tokens: int


class FakeClient:
    def __init__(self, failures: Sequence[Exception] | None = None, size: int = DIMENSIONS) -> None:
        self.calls: list[dict[str, Any]] = []
        self.failures = list(failures or [])
        self.size = size
        self.short = False

    async def embed(
        self,
        texts: list[str],
        model: str,
        input_type: str,
        output_dimension: int,
    ) -> Answer:
        self.calls.append(
            {"texts": texts, "model": model, "type": input_type, "size": output_dimension}
        )
        if self.failures:
            raise self.failures.pop(0)
        count = len(texts) - (1 if self.short else 0)
        return Answer([[0.5] * self.size for _ in range(count)], total_tokens=len(texts))


def embedder(client: FakeClient | None, waits: list[float] | None = None) -> VoyageEmbedder:
    async def sleep(seconds: float) -> None:
        if waits is not None:
            waits.append(seconds)

    return VoyageEmbedder("voyage-code-4", client, sleep=sleep)


async def failure(embed: VoyageEmbedder, texts: list[str] | None = None) -> AppError:
    with pytest.raises(AppError) as caught:
        await embed.embed_documents(texts or ["a"])
    return caught.value


async def test_documents_and_queries_use_their_input_type_and_size() -> None:
    client = FakeClient()
    embed = embedder(client)

    documents = await embed.embed_documents(["a", "b"])
    query = await embed.embed_query("q")

    assert len(documents.vectors) == 2
    assert documents.tokens == 2
    assert len(query.vectors) == 1
    assert [(c["type"], c["size"], c["model"]) for c in client.calls] == [
        ("document", DIMENSIONS, "voyage-code-4"),
        ("query", DIMENSIONS, "voyage-code-4"),
    ]


async def test_nothing_is_sent_for_no_texts() -> None:
    client = FakeClient()

    result = await embedder(client).embed_documents([])

    assert result.vectors == []
    assert client.calls == []


async def test_batches_respect_the_count_and_size_limits() -> None:
    client = FakeClient()
    texts = [f"{i}" for i in range(MAX_BATCH_TEXTS + 5)]
    big = ["x" * (MAX_BATCH_CHARS // 2 + 1)] * 3

    result = await embedder(client).embed_documents(texts + big)

    assert len(result.vectors) == len(texts) + 3
    assert result.tokens == len(texts) + 3
    for call in client.calls:
        assert len(call["texts"]) <= MAX_BATCH_TEXTS
        assert sum(map(len, call["texts"])) <= MAX_BATCH_CHARS or len(call["texts"]) == 1
    assert [t for call in client.calls for t in call["texts"]] == texts + big


@pytest.mark.parametrize(
    "problem",
    [
        voyage_error.RateLimitError("slow"),
        voyage_error.ServiceUnavailableError("down"),
        voyage_error.ServerError("500"),
        voyage_error.Timeout("t"),
        voyage_error.APIConnectionError("c"),
        TimeoutError(),
    ],
    ids=lambda error: type(error).__name__,
)
async def test_passing_failures_are_retried_three_times(problem: Exception) -> None:
    waits: list[float] = []
    client = FakeClient([problem for _ in range(3)])

    result = await embedder(client, waits).embed_documents(["a"])

    assert len(result.vectors) == 1
    assert len(client.calls) == 4
    assert waits == sorted(waits)
    assert len(waits) == 3


async def test_a_lasting_failure_reports_the_search_service() -> None:
    client = FakeClient([voyage_error.RateLimitError("slow") for _ in range(4)])

    error = await failure(embedder(client))

    assert error.code is ErrorCode.SEARCH_SERVICE_UNAVAILABLE
    assert len(client.calls) == 4


@pytest.mark.parametrize(
    "problem",
    [
        voyage_error.AuthenticationError("bad key pa-secret"),
        voyage_error.InvalidRequestError("text pa-secret"),
        RuntimeError("boom pa-secret"),
    ],
    ids=lambda error: type(error).__name__,
)
async def test_other_failures_are_not_retried_and_hide_their_text(problem: Exception) -> None:
    client = FakeClient([problem])

    error = await failure(embedder(client))

    assert error.code is ErrorCode.SEARCH_SERVICE_UNAVAILABLE
    assert "pa-secret" not in error.message
    assert len(client.calls) == 1


async def test_a_missing_key_is_reported_without_a_call() -> None:
    error = await failure(embedder(None))

    assert error.code is ErrorCode.NOT_CONFIGURED
    assert "VOYAGE_APIKEY" in error.message


async def test_vectors_of_another_size_are_refused() -> None:
    error = await failure(embedder(FakeClient(size=512)))

    assert error.code is ErrorCode.SEARCH_SERVICE_UNAVAILABLE


async def test_a_missing_vector_is_refused() -> None:
    client = FakeClient()
    client.short = True

    error = await failure(embedder(client), ["a", "b"])

    assert error.code is ErrorCode.SEARCH_SERVICE_UNAVAILABLE


def test_the_adapter_is_built_from_settings(make_settings: Any) -> None:
    configured = VoyageEmbedder.from_settings(make_settings(voyage_apikey="al-test"))
    missing = VoyageEmbedder.from_settings(make_settings())

    assert configured.model == "voyage-code-4"
    assert configured.configured
    assert not missing.configured
