from typing import Any

import pytest
from voyageai import error as voyage_error

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.providers.rerank import PassThroughReranker, VoyageReranker
from app.retrieval.hybrid import MAX_KEPT_DEFINITIONS, Retriever
from app.retrieval.models import SearchPlan
from app.storage.database import Database
from fakes import FakeEmbedder
from retrieval.support import indexed

PLAN = SearchPlan(query="how are invoices sent")


async def test_the_reranker_orders_the_pieces(settings: Settings, database: Database) -> None:
    search = await indexed(settings, database)

    result = await search.retriever.search(search.version, PLAN)

    scores = [c.score for c in result.selected]
    assert scores == sorted(scores, reverse=True)  # pyright: ignore[reportArgumentType]
    query, documents = search.reranker.calls[0]
    assert query == PLAN.query
    assert all(text.startswith("File: ") for text in documents)
    assert [u.service for u in result.usage] == ["embedding", "rerank"]


async def test_exact_definitions_are_kept_whatever_the_reranker_says(
    settings: Settings, database: Database
) -> None:
    small = settings.model_copy(update={"evidence_max_pieces": 4})
    files = {
        **{f"m{i}.py": f"def handler_{i}():\n    return 'handler words here'\n" for i in range(9)},
    }
    search = await indexed(small, database, files)
    names = [f"handler_{i}" for i in range(5)]
    plan = SearchPlan(query="handler words here", identifiers=names)

    result = await search.retriever.search(search.version, plan)

    exact = [c for c in result.selected if "exact" in c.methods]
    assert len(exact) >= MAX_KEPT_DEFINITIONS


@pytest.mark.parametrize(
    ("minimum", "score", "identifiers", "decision"),
    [
        (None, 0.0, [], "enough"),
        (0.5, 0.4, [], "insufficient"),
        (0.5, 0.5, [], "enough"),
        (0.5, 0.1, ["InvoiceSender"], "enough"),
        (0.5, 0.1, ["NoSuchThing"], "insufficient"),
    ],
)
async def test_the_evidence_gate(
    settings: Settings,
    database: Database,
    minimum: float | None,
    score: float,
    identifiers: list[str],
    decision: str,
) -> None:
    search = await indexed(settings.model_copy(update={"evidence_min_score": minimum}), database)
    search.reranker.fixed = score

    result = await search.retriever.search(
        search.version, SearchPlan(query="unrelated words", identifiers=identifiers)
    )

    assert result.decision == decision
    assert result.closest_files
    assert len(result.closest_files) <= 5
    if decision == "insufficient":
        assert "open_closest_file" in result.tips


async def test_a_rerank_failure_uses_fusion_order_and_skips_the_gate(
    settings: Settings, database: Database
) -> None:
    search = await indexed(settings.model_copy(update={"evidence_min_score": 0.9}), database)
    search.reranker.error = AppError(ErrorCode.SEARCH_SERVICE_UNAVAILABLE)

    result = await search.retriever.search(search.version, PLAN)

    assert result.search_limited
    assert result.decision == "enough"
    assert all(c.score is None for c in result.selected)


async def test_an_embedding_failure_leaves_the_other_methods(
    settings: Settings, database: Database
) -> None:
    search = await indexed(settings, database)

    async def fail(_: str) -> None:
        raise AppError(ErrorCode.SEARCH_SERVICE_UNAVAILABLE)

    search.system.embedder.embed_query = fail  # pyright: ignore[reportAttributeAccessIssue]

    result = await search.retriever.search(
        search.version, SearchPlan(query="InvoiceSender", identifiers=["InvoiceSender"])
    )

    assert result.search_limited
    assert not result.model_mismatch
    assert result.selected
    assert not any("semantic" in c.methods for c in result.candidates)


async def test_another_embedding_model_is_not_mixed_in(
    settings: Settings, database: Database
) -> None:
    search = await indexed(settings, database)
    other = FakeEmbedder("voyage-4")
    retriever = Retriever(database, other, search.reranker, settings)

    result = await retriever.search(search.version, PLAN)

    assert result.search_limited
    assert result.model_mismatch
    assert not any("semantic" in c.methods for c in result.candidates)


async def test_reranking_can_be_turned_off(settings: Settings, database: Database) -> None:
    search = await indexed(settings, database)
    retriever = Retriever(database, search.system.embedder, PassThroughReranker(), settings)

    result = await retriever.search(search.version, PLAN)

    assert not result.search_limited
    assert all(c.score is None for c in result.selected)


class Client:
    def __init__(self, failures: list[Exception] | None = None) -> None:
        self.calls = 0
        self.failures = failures or []

    async def rerank(self, query: str, documents: list[str], model: str) -> Any:
        from types import SimpleNamespace

        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        results = [SimpleNamespace(index=i, relevance_score=i / 10) for i in range(len(documents))]
        return SimpleNamespace(results=results[::-1], total_tokens=7)


async def no_wait(_: float) -> None:
    return None


async def test_voyage_scores_come_back_in_document_order() -> None:
    reranker = VoyageReranker("rerank-3", Client(), sleep=no_wait)

    result = await reranker.rerank("q", ["a", "b", "c"])

    assert result.scores == [0.0, 0.1, 0.2]
    assert result.tokens == 7
    assert (await reranker.rerank("q", [])).scores == []


async def test_voyage_failures_are_retried_three_times() -> None:
    client = Client([voyage_error.RateLimitError("slow") for _ in range(4)])

    with pytest.raises(AppError) as caught:
        await VoyageReranker("rerank-3", client, sleep=no_wait).rerank("q", ["a"])

    assert caught.value.code is ErrorCode.SEARCH_SERVICE_UNAVAILABLE
    assert client.calls == 4


async def test_a_missing_key_fails_the_rerank() -> None:
    with pytest.raises(AppError) as caught:
        await VoyageReranker("rerank-3", None).rerank("q", ["a"])

    assert caught.value.code is ErrorCode.NOT_CONFIGURED
