import sqlite3
from collections.abc import Iterator

import pytest

from app.retrieval.filters import SearchFilters
from app.storage.database import Database
from app.storage.keywords import KeywordEntry, SqliteKeywordIndex
from app.storage.migrate import migrate
from app.storage.vectors import SqliteVectorIndex, VectorEntry
from app.storage.versions import delete_repository, delete_versions
from fakes import fake_vector

vectors = SqliteVectorIndex()
keywords = SqliteKeywordIndex()

# chunk id: version, path, language, kind, symbol name, symbol kind, content
CHUNKS = {
    1: (1, "app/users.py", "python", "source", "find_user", "function", "def find_user(id): pass"),
    2: (1, "app/orders.py", "python", "source", "create_order", "function", "create an order"),
    3: (1, "web/users.ts", "typescript", "source", "findUser", "function", "find the user here"),
    4: (1, "docs/users.md", "md", "docs", "", "", "How to find a user"),
    # The same code in another repository's version.
    5: (2, "app/users.py", "python", "source", "find_user", "function", "def find_user(id): pass"),
}


@pytest.fixture
def connection(database: Database) -> Iterator[sqlite3.Connection]:
    with database.connect() as connection:
        for repository, version in (("r1", 1), ("r2", 2)):
            connection.execute("begin")
            connection.execute(
                "insert into repository (id, name, source_type, source_key, created_at, "
                "updated_at) values (?, ?, 'zip', ?, 'now', 'now')",
                (repository, repository, repository),
            )
            connection.execute(
                "insert into repository_version (id, repository_id, status, revision, "
                "embedding_model, embedding_dimensions) values (?, ?, 'current', 'r', 'm', 1024)",
                (version, repository),
            )
            connection.execute("commit")
        for chunk_id, (version, path, language, kind, name, symbol_kind, content) in CHUNKS.items():
            file_id = f"f{chunk_id}"
            connection.execute(
                "insert into file (id, version_id, path, language, kind, size_bytes, status, "
                "content) values (?, ?, ?, ?, ?, 1, 'indexed', ?)",
                (file_id, version, path, language, kind, content),
            )
            connection.execute(
                "insert into chunk (id, version_id, file_id, line_start, line_end, language, "
                "file_kind, symbol_kind, content, token_estimate) "
                "values (?, ?, ?, 1, 1, ?, ?, ?, ?, 5)",
                (chunk_id, version, file_id, language, kind, symbol_kind or None, content),
            )
            vectors.add(
                connection,
                [
                    VectorEntry(
                        chunk_id=chunk_id,
                        version_id=version,
                        language=language,
                        file_kind=kind,
                        symbol_kind=symbol_kind,
                        embedding=fake_vector(content),
                    )
                ],
            )
            keywords.add(
                connection,
                [KeywordEntry(chunk_id=chunk_id, path=path, symbol_name=name, content=content)],
            )
        yield connection


def near(
    connection: sqlite3.Connection,
    version: int = 1,
    filters: SearchFilters | None = None,
    limit: int = 10,
) -> list[int]:
    query = fake_vector("def find_user(id): pass")
    found = vectors.search(connection, version, query, filters or SearchFilters(), limit)
    return [match.chunk_id for match in found]


def words(
    connection: sqlite3.Connection,
    *terms: str,
    version: int = 1,
    filters: SearchFilters | None = None,
) -> list[int]:
    found = keywords.search(connection, version, list(terms), filters or SearchFilters(), 10)
    return [match.chunk_id for match in found]


def test_search_returns_the_closest_first(connection: sqlite3.Connection) -> None:
    found = near(connection)

    assert found[0] == 1
    assert sorted(found) == [1, 2, 3, 4]
    assert len(near(connection, limit=2)) == 2


def test_searches_never_leave_their_version(connection: sqlite3.Connection) -> None:
    assert near(connection, version=2) == [5]
    assert words(connection, "find_user", version=2) == [5]
    assert 5 not in near(connection) + words(connection, "find_user")
    assert near(connection, version=9) == []
    assert words(connection, "find_user", version=9) == []


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (SearchFilters(languages=["python"]), {1, 2}),
        (SearchFilters(languages=["python", "typescript"]), {1, 2, 3}),
        (SearchFilters(file_kinds=["docs"]), {4}),
        (SearchFilters(symbol_kinds=["function"]), {1, 2, 3}),
        (SearchFilters(path_prefix="app/"), {1, 2}),
        (SearchFilters(path_prefix="app/users.py"), {1}),
        (SearchFilters(languages=["python"], path_prefix="web/"), set[int]()),
        (SearchFilters(languages=["cobol"]), set[int]()),
    ],
)
def test_filters(
    connection: sqlite3.Connection, filters: SearchFilters, expected: set[int]
) -> None:
    assert set(near(connection, filters=filters)) == expected
    matching = words(connection, "find", "order", "user", filters=filters)
    assert set(matching) <= expected
    assert bool(matching) == bool(expected)


@pytest.mark.parametrize("prefix", ["APP/", "%", "app/%", "_pp/"])
def test_a_path_prefix_is_plain_text(connection: sqlite3.Connection, prefix: str) -> None:
    assert near(connection, filters=SearchFilters(path_prefix=prefix)) == []


def test_keywords_match_names_paths_and_content(connection: sqlite3.Connection) -> None:
    assert words(connection, "create_order") == [2]
    assert words(connection, "FINDUSER") == [3]
    assert set(words(connection, "users.md")) == {4}
    assert words(connection, "an order") == [2]


@pytest.mark.parametrize(
    "terms", [[], ["ab"], [""], ['"'], ["a AND b OR ("], ["find*"], ["column:content"], ["NEAR("]]
)
def test_search_text_is_never_read_as_query_syntax(
    connection: sqlite3.Connection, terms: list[str]
) -> None:
    keywords.search(connection, 1, terms, SearchFilters(), 10)


def count(connection: sqlite3.Connection, table: str) -> int:
    return connection.execute(f"select count(*) from {table}").fetchone()[0]  # noqa: S608


def test_deleting_a_version_removes_its_search_rows_only(
    connection: sqlite3.Connection,
) -> None:
    delete_versions(connection, [1])

    assert count(connection, "chunk") == 1
    assert count(connection, "chunk_vector") == 1
    assert count(connection, "chunk_fts") == 1
    assert near(connection, version=2) == [5]


def test_deleting_a_repository_leaves_no_search_rows(connection: sqlite3.Connection) -> None:
    delete_repository(connection, "r1")
    delete_repository(connection, "r2")

    for table in ("chunk", "chunk_vector", "chunk_fts", "file", "repository_version"):
        assert count(connection, table) == 0


def test_ids_are_not_reused(connection: sqlite3.Connection) -> None:
    delete_versions(connection, [2])
    row = connection.execute(
        "insert into chunk (version_id, file_id, line_start, line_end, content, "
        "token_estimate, file_kind) values (1, 'f1', 1, 1, 'x', 1, 'source') returning id"
    ).fetchone()

    assert row[0] == 6


def test_the_migration_is_applied_once(database: Database) -> None:
    assert migrate(database) == []
