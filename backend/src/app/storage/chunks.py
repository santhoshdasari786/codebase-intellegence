"""SQL for pieces of files. Callers own the connection and transaction."""

import sqlite3
from collections.abc import Iterator

from pydantic import BaseModel, ConfigDict

from app.analysis.chunking import Chunk
from app.analysis.parsers.base import ParsedSymbol
from app.repositories.models import FileKind, ParseStatus
from app.storage.keywords import KeywordEntry, SqliteKeywordIndex

_KEYWORDS = SqliteKeywordIndex()


class FileToChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    path: str
    language: str
    kind: FileKind
    parse_status: ParseStatus
    content: str
    symbols: list[ParsedSymbol]
    symbol_ids: list[str]


class StoredChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    path: str
    chunk: Chunk


def files_to_chunk(connection: sqlite3.Connection, version_id: int) -> Iterator[FileToChunk]:
    """Indexed files one at a time, with the symbols found in each."""

    files = connection.execute(
        "select id, path, language, kind, parse_status, content from file "
        "where version_id = ? and status = 'indexed' order by path",
        (version_id,),
    )
    for file in files:
        rows = connection.execute(
            "select id, name, qualified_name, kind, signature, line_start, line_end "
            "from symbol where file_id = ? order by line_start, line_end desc",
            (file["id"],),
        ).fetchall()
        yield FileToChunk(
            id=file["id"],
            path=file["path"],
            language=file["language"],
            kind=file["kind"],
            parse_status=file["parse_status"],
            content=file["content"],
            symbols=[
                ParsedSymbol(
                    name=row["name"],
                    qualified_name=row["qualified_name"],
                    kind=row["kind"],
                    signature=row["signature"] or "",
                    line_start=row["line_start"],
                    line_end=row["line_end"],
                )
                for row in rows
            ],
            symbol_ids=[row["id"] for row in rows],
        )


def insert_chunks(
    connection: sqlite3.Connection, version_id: int, file: FileToChunk, chunks: list[Chunk]
) -> None:
    """Store the pieces and add them to the keyword index."""

    entries: list[KeywordEntry] = []
    for chunk in chunks:
        row = connection.execute(
            "insert into chunk (version_id, file_id, symbol_id, line_start, line_end, "
            "language, file_kind, symbol_kind, content, token_estimate) "
            "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) returning id",
            (
                version_id,
                file.id,
                None if chunk.symbol is None else file.symbol_ids[chunk.symbol],
                chunk.line_start,
                chunk.line_end,
                chunk.language,
                chunk.file_kind,
                chunk.symbol_kind,
                chunk.content,
                chunk.token_estimate,
            ),
        ).fetchone()
        entries.append(
            KeywordEntry(
                chunk_id=row[0],
                path=file.path,
                symbol_name=chunk.symbol_name or "",
                content=chunk.content,
            )
        )
    _KEYWORDS.add(connection, entries)


def count_chunks(connection: sqlite3.Connection, version_id: int) -> int:
    row = connection.execute(
        "select count(*) from chunk where version_id = ?", (version_id,)
    ).fetchone()
    return int(row[0])


def chunks_after(
    connection: sqlite3.Connection, version_id: int, after_id: int, limit: int
) -> list[StoredChunk]:
    rows = connection.execute(
        "select chunk.id, file.path, chunk.line_start, chunk.line_end, chunk.content, "
        "chunk.token_estimate, chunk.language, chunk.file_kind, chunk.symbol_kind, "
        "symbol.name as symbol_name from chunk join file on file.id = chunk.file_id "
        "left join symbol on symbol.id = chunk.symbol_id "
        "where chunk.version_id = ? and chunk.id > ? order by chunk.id limit ?",
        (version_id, after_id, limit),
    ).fetchall()
    return [
        StoredChunk(
            id=row["id"],
            path=row["path"],
            chunk=Chunk(
                line_start=row["line_start"],
                line_end=row["line_end"],
                content=row["content"],
                token_estimate=row["token_estimate"],
                language=row["language"] or "unknown",
                file_kind=row["file_kind"],
                symbol_name=row["symbol_name"],
                symbol_kind=row["symbol_kind"],
            ),
        )
        for row in rows
    ]
