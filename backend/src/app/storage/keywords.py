"""Exact and word search: an FTS5 index over paths, symbol names and content."""

import sqlite3
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.retrieval.filters import SearchFilters
from app.storage.search import PREFIX_CHUNKS, Match, one_of

# The trigram index finds nothing shorter than this.
MIN_TERM_CHARS = 3


class KeywordEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: int
    path: str
    symbol_name: str
    content: str


class KeywordIndex(Protocol):
    def add(self, connection: sqlite3.Connection, entries: list[KeywordEntry]) -> None: ...

    def search(
        self,
        connection: sqlite3.Connection,
        version_id: int,
        terms: list[str],
        filters: SearchFilters,
        limit: int,
    ) -> list[Match]: ...

    def delete(self, connection: sqlite3.Connection, version_id: int) -> None: ...


def _expression(terms: list[str]) -> str:
    """Each term as a quoted string, so nothing in it is read as query syntax."""

    cleaned = (term.replace("\x00", "") for term in terms)
    return " OR ".join(
        '"' + term.replace('"', '""') + '"' for term in cleaned if len(term) >= MIN_TERM_CHARS
    )


class SqliteKeywordIndex:
    def add(self, connection: sqlite3.Connection, entries: list[KeywordEntry]) -> None:
        connection.executemany(
            "insert into chunk_fts (rowid, path, symbol_name, content) values (?, ?, ?, ?)",
            [(e.chunk_id, e.path, e.symbol_name, e.content) for e in entries],
        )

    def search(
        self,
        connection: sqlite3.Connection,
        version_id: int,
        terms: list[str],
        filters: SearchFilters,
        limit: int,
    ) -> list[Match]:
        expression = _expression(terms)
        if not expression:
            return []
        sql = (
            "select chunk.id, bm25(chunk_fts) as score from chunk_fts "
            "join chunk on chunk.id = chunk_fts.rowid "
            "where chunk_fts match ? and chunk.version_id = ?"
        )
        values: list[object] = [expression, version_id]
        for column, wanted in (
            ("chunk.language", filters.languages),
            ("chunk.file_kind", filters.file_kinds),
            ("chunk.symbol_kind", filters.symbol_kinds),
        ):
            if wanted:
                sql += one_of(column, wanted)
                values += wanted
        if filters.path_prefix:
            sql += f" and chunk.id in ({PREFIX_CHUNKS})"
            values += [version_id, filters.path_prefix, filters.path_prefix]
        rows = connection.execute(
            f"{sql} order by score, chunk.id limit ?", [*values, limit]
        ).fetchall()
        return [Match(chunk_id=row[0], score=row[1]) for row in rows]

    def delete(self, connection: sqlite3.Connection, version_id: int) -> None:
        removed = connection.execute(
            "delete from chunk_fts where rowid in (select id from chunk where version_id = ?)",
            (version_id,),
        ).rowcount
        if removed:
            # Merging the index drops the removed words from it.
            connection.execute("insert into chunk_fts (chunk_fts) values ('optimize')")
