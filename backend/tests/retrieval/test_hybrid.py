from uuid import UUID

import pytest

from app.core.settings import Settings
from app.retrieval.filters import SearchFilters
from app.retrieval.hybrid import RRF_K, fuse
from app.retrieval.models import RetrievalResult, SearchPlan
from app.storage.database import Database
from retrieval.support import FILES, Search, indexed


@pytest.fixture
async def search(settings: Settings, database: Database) -> Search:
    return await indexed(settings, database)


def plan(query: str, **values: object) -> SearchPlan:
    from app.retrieval.planner import find_identifiers, find_intent

    values.setdefault("identifiers", find_identifiers(query))
    values.setdefault("intent", find_intent(query))
    return SearchPlan.model_validate({"query": query, **values})


def paths(result: RetrievalResult) -> list[str]:
    return [item.path for item in result.selected]


def test_rank_fusion_rewards_agreement() -> None:
    fused = fuse({"keyword": [1, 2, 3], "semantic": [3, 1, 4]})

    assert [chunk for chunk, _, _ in fused] == [1, 3, 2, 4]
    first = fused[0]
    assert first[1] == pytest.approx(1 / (RRF_K + 1) + 1 / (RRF_K + 2))
    assert first[2] == ["keyword", "semantic"]
    assert fuse({}) == []


async def test_an_exact_definition_is_found_and_marked(search: Search) -> None:
    result = await search.retriever.search(
        search.version, plan("Where is verify_password defined?")
    )

    first = result.selected[0]
    assert (first.path, first.line_start) == ("app/auth.py", 4)
    assert "exact" in first.methods
    assert "keyword" in first.methods
    assert result.decision == "enough"
    assert result.search_limited is False


@pytest.mark.parametrize(
    ("query", "path"),
    [
        ("What is in app/auth.py?", "app/auth.py"),
        ("What does POST /login do?", "app/main.py"),
        ("Where is httpx declared?", "pyproject.toml"),
        ("Explain InvoiceSender.send_invoice", "app/billing.py"),
    ],
)
async def test_files_endpoints_and_packages_match_exactly(
    search: Search, query: str, path: str
) -> None:
    result = await search.retriever.search(search.version, plan(query))

    assert any(c.path == path and "exact" in c.methods for c in result.selected)


async def test_meaning_and_words_find_code(search: Search) -> None:
    result = await search.retriever.search(
        search.version, plan("compare the hash of a password with the stored one")
    )

    assert paths(result)[0] == "app/auth.py"
    assert {"keyword", "semantic"} <= set(result.selected[0].methods)


async def test_user_filters_win_over_inferred_ones(search: Search) -> None:
    result = await search.retriever.search(
        search.version,
        plan(
            "cart item",
            filters=SearchFilters(languages=["typescript"]),
            inferred=SearchFilters(languages=["python"], path_prefix="web/"),
        ),
    )

    assert paths(result) == ["web/cart.ts"]
    assert result.applied_filters == SearchFilters(languages=["typescript"], path_prefix="web/")


async def test_an_inferred_filter_that_finds_nothing_is_dropped(search: Search) -> None:
    result = await search.retriever.search(
        search.version, plan("password hash", inferred=SearchFilters(languages=["cobol"]))
    )

    assert "app/auth.py" in paths(result)
    assert result.applied_filters == SearchFilters()


async def test_a_user_filter_that_finds_nothing_stays(search: Search) -> None:
    result = await search.retriever.search(
        search.version, plan("password", filters=SearchFilters(languages=["cobol"]))
    )

    assert result.candidates == []
    assert result.decision == "insufficient"
    assert result.tips == ["use_exact_name", "remove_filters"]


@pytest.mark.parametrize(
    ("query", "wanted"),
    [
        ("Which endpoints exist?", {"app/main.py"}),
        ("What are the main dependencies?", {"pyproject.toml"}),
        ("What imports app/auth.py?", {"app/main.py", "app/auth.py"}),
    ],
)
async def test_facts_add_their_source_lines_as_evidence(
    search: Search, query: str, wanted: set[str]
) -> None:
    result = await search.retriever.search(search.version, plan(query))

    from_facts = {c.path for c in result.selected if "facts" in c.methods}
    assert wanted <= from_facts


async def test_a_chosen_endpoint_is_always_included(search: Search, database: Database) -> None:
    with database.connect() as connection:
        endpoint = connection.execute("select id from endpoint where path = '/health'").fetchone()[
            0
        ]

    result = await search.retriever.search(
        search.version, plan("what is this", endpoint_id=UUID(endpoint))
    )

    first = result.selected[0]
    assert first.path == "app/main.py"
    assert first.line_start <= 13 <= first.line_end
    assert result.decision == "enough"


async def test_nothing_crosses_repositories_or_versions(
    settings: Settings, database: Database
) -> None:
    first = await indexed(settings, database)
    other_files = {path: text + "# other copy\n" for path, text in FILES.items() if "py" in path}
    second = await indexed(settings, database, other_files)

    result = await first.retriever.search(first.version, plan("verify_password login endpoints"))

    assert result.candidates
    assert not any("other copy" in c.content for c in result.candidates)
    with database.connect() as connection:
        versions = {
            connection.execute(
                "select version_id from chunk where id = ?", (c.chunk_id,)
            ).fetchone()[0]
            for c in result.candidates
        }
    assert versions == {first.version}
    assert second.version != first.version


async def test_an_endpoint_of_another_version_is_ignored(
    settings: Settings, database: Database
) -> None:
    first = await indexed(settings, database)
    second = await indexed(settings, database, {"other.py": FILES["app/main.py"] + "# second\n"})
    with database.connect() as connection:
        foreign = connection.execute(
            "select id from endpoint where version_id = ? limit 1", (second.version,)
        ).fetchone()[0]

    result = await first.retriever.search(first.version, plan("zzz qqq", endpoint_id=UUID(foreign)))

    assert not any("# second" in c.content for c in result.candidates)


async def test_selected_pieces_are_limited(settings: Settings, database: Database) -> None:
    small = settings.model_copy(update={"evidence_max_pieces": 2})
    search = await indexed(small, database)

    result = await search.retriever.search(search.version, plan("password invoice cart guide"))

    assert len(result.selected) == 2
    assert [c.rank for c in result.candidates] == list(range(1, len(result.candidates) + 1))
    assert {c.chunk_id for c in result.selected} == {
        c.chunk_id for c in result.candidates if c.used
    }
