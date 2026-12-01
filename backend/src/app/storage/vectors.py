"""Meaning search: vectors in sqlite-vec, partitioned by version."""

import sqlite3
from typing import Protocol

import sqlite_vec  # pyright: ignore[reportMissingTypeStubs] - the package ships no types
from pydantic import BaseModel, ConfigDict

from app.retrieval.filters import SearchFilters
from app.storage.search import PREFIX_CHUNKS, Match, one_of


class VectorEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: int
    version_id: int
    language: str
    file_kind: str
    # Empty when the piece belongs to no symbol; the table takes no nulls.
    symbol_kind: str
    embedding: list[float]


class VectorIndex(Protocol):
    def add(self, connection: sqlite3.Connection, entries: list[VectorEntry]) -> None: ...

    def search(
        self,
        connection: sqlite3.Connection,
        version_id: int,
        embedding: list[float],
        filters: SearchFilters,
        limit: int,
    ) -> list[Match]: ...

    def delete(self, connection: sqlite3.Connection, version_id: int) -> None: ...


def _serialize(embedding: list[float]) -> bytes:
    packed: bytes = sqlite_vec.serialize_float32(embedding)  # pyright: ignore[reportUnknownMemberType]
    return packed


class SqliteVectorIndex:
    def add(self, connection: sqlite3.Connection, entries: list[VectorEntry]) -> None:
        connection.executemany(
            "insert into chunk_vector (chunk_id, version_id, language, file_kind, "
            "symbol_kind, embedding) values (?, ?, ?, ?, ?, ?)",
            [
                (
                    entry.chunk_id,
                    entry.version_id,
                    entry.language,
                    entry.file_kind,
                    entry.symbol_kind,
                    _serialize(entry.embedding),
                )
                for entry in entries
            ],
        )

    def search(
        self,
        connection: sqlite3.Connection,
        version_id: int,
        embedding: list[float],
        filters: SearchFilters,
        limit: int,
    ) -> list[Match]:
        sql = (
            "select chunk_id, distance from chunk_vector "
            "where embedding match ? and k = ? and version_id = ?"
        )
        values: list[object] = [_serialize(embedding), limit, version_id]
        for column, wanted in (
            ("language", filters.languages),
            ("file_kind", filters.file_kinds),
            ("symbol_kind", filters.symbol_kinds),
        ):
            if wanted:
                sql += one_of(column, wanted)
                values += wanted
        if filters.path_prefix:
            sql += f" and chunk_id in ({PREFIX_CHUNKS})"
            values += [version_id, filters.path_prefix, filters.path_prefix]
        rows = connection.execute(f"{sql} order by distance", values).fetchall()
        return [Match(chunk_id=row[0], score=row[1]) for row in rows]

    def delete(self, connection: sqlite3.Connection, version_id: int) -> None:
        connection.execute(
            "delete from chunk_vector where chunk_id in "
            "(select id from chunk where version_id = ?)",
            (version_id,),
        )
