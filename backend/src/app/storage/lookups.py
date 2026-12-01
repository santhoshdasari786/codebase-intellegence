"""Find the pieces behind names and extracted facts, always within one version."""

import sqlite3

from pydantic import BaseModel, ConfigDict

from app.retrieval.filters import SearchFilters
from app.storage.search import PREFIX_CHUNKS, one_of

MAX_MATCHES = 40
# The piece of a file that covers a line, the narrowest first.
_COVERING = (
    "select chunk.id from chunk where chunk.file_id = ? and chunk.line_start <= ? "
    "and chunk.line_end >= ? order by chunk.line_end - chunk.line_start, chunk.id limit 1"
)


class ChunkRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    file_id: str
    path: str
    line_start: int
    line_end: int
    content: str
    language: str | None
    symbol_name: str | None
    symbol_kind: str | None


def _covering(connection: sqlite3.Connection, places: list[tuple[str, int]]) -> list[int]:
    found: dict[int, None] = {}
    for file_id, line in places[:MAX_MATCHES]:
        row = connection.execute(_COVERING, (file_id, line, line)).fetchone()
        if row is not None:
            found[row[0]] = None
    return list(found)


def definition_chunks(connection: sqlite3.Connection, version_id: int, name: str) -> list[int]:
    """Where a symbol of this name starts."""

    rows = connection.execute(
        "select file_id, line_start from symbol where version_id = ? "
        "and (name = ? collate nocase or qualified_name = ? collate nocase) "
        "and kind != 'module' order by (name = ?) desc, line_end - line_start desc limit ?",
        (version_id, name, name, name, MAX_MATCHES),
    ).fetchall()
    if not rows and "." in name:
        # `package.module.Class.method` is found by its last two parts.
        shorter = name.split(".", 1)[1]
        return definition_chunks(connection, version_id, shorter)
    # The line after leading comments is inside the same piece.
    return _covering(connection, [(row["file_id"], row["line_start"]) for row in rows])


def file_chunks(connection: sqlite3.Connection, version_id: int, name: str) -> list[int]:
    """The first piece of a file named by its path or file name."""

    rows = connection.execute(
        "select min(chunk.id) from chunk join file on file.id = chunk.file_id "
        "where chunk.version_id = ? and (file.path = ? or substr(file.path, -length(?) - 1) "
        "= '/' || ?) group by file.id order by file.path limit ?",
        (version_id, name, name, name, MAX_MATCHES),
    ).fetchall()
    return [row[0] for row in rows]


def endpoint_chunks(
    connection: sqlite3.Connection,
    version_id: int,
    *,
    path: str | None = None,
    endpoint_id: str | None = None,
    words: list[str] | None = None,
) -> list[int]:
    """The source of endpoints: one by id, those with a path, or those matching words."""

    sql = "select file_id, line_start, path, handler from endpoint where version_id = ?"
    values: list[object] = [version_id]
    if path is not None:
        sql += " and path = ?"
        values.append(path)
    if endpoint_id is not None:
        sql += " and id = ?"
        values.append(endpoint_id)
    rows = connection.execute(f"{sql} order by path, method limit 500", values).fetchall()
    if words:
        matching = [
            row
            for row in rows
            if any(w in f"{row['path']} {row['handler']}".lower() for w in words)
        ]
        rows = matching or rows
    return _covering(connection, [(row["file_id"], row["line_start"]) for row in rows])


def dependency_chunks(
    connection: sqlite3.Connection, version_id: int, normalized_name: str | None = None
) -> list[int]:
    """The manifest lines declaring a package, or the runtime packages."""

    rows = connection.execute(
        "select manifest_file_id, coalesce(line_start, 1) as line from dependency "
        "where version_id = ? and (normalized_name = ? or (? is null and scope = 'runtime')) "
        "order by manifest_file_id, line limit 500",
        (version_id, normalized_name, normalized_name),
    ).fetchall()
    # Several packages usually share one piece of the manifest.
    places = dict.fromkeys((row["manifest_file_id"], row["line"]) for row in rows)
    return _covering(connection, list(places))


def relationship_chunks(connection: sqlite3.Connection, version_id: int, name: str) -> list[int]:
    """For a file named by path, module or symbol: it, and the lines that import it."""

    targets = connection.execute(
        "select id from file where version_id = ? and (path = ? "
        "or substr(path, -length(?) - 1) = '/' || ?) "
        "union select file_id from symbol where version_id = ? and name = ? collate nocase "
        "limit 5",
        (version_id, name, name, name, version_id, name),
    ).fetchall()
    places: list[tuple[str, int]] = []
    for target in targets:
        places.append((target[0], 1))
        rows = connection.execute(
            "select file_id, line_start from import_edge "
            "where version_id = ? and target_file_id = ? order by file_id, line_start limit 20",
            (version_id, target[0]),
        ).fetchall()
        places += [(row["file_id"], row["line_start"]) for row in rows]
    found = _covering(connection, places)
    # A file's first line may be blank, so its first piece stands for it.
    for target in targets:
        row = connection.execute(
            "select min(id) from chunk where file_id = ?", (target[0],)
        ).fetchone()
        if row[0] is not None and row[0] not in found:
            found.insert(0, row[0])
    return found


def matching_filters(
    connection: sqlite3.Connection,
    version_id: int,
    chunk_ids: list[int],
    filters: SearchFilters,
) -> set[int]:
    """Those of the pieces that belong to the version and pass the filters."""

    if not chunk_ids:
        return set()
    # Only placeholders are added to the text; every value is bound.
    sql = f"select id from chunk where version_id = ?{one_of('id', [''] * len(chunk_ids))}"  # noqa: S608
    values: list[object] = [version_id, *chunk_ids]
    for column, wanted in (
        ("language", filters.languages),
        ("file_kind", filters.file_kinds),
        ("symbol_kind", filters.symbol_kinds),
    ):
        if wanted:
            sql += one_of(column, wanted)
            values += wanted
    if filters.path_prefix:
        sql += f" and id in ({PREFIX_CHUNKS})"
        values += [version_id, filters.path_prefix, filters.path_prefix]
    return {row[0] for row in connection.execute(sql, values).fetchall()}


def chunk_rows(
    connection: sqlite3.Connection, version_id: int, chunk_ids: list[int]
) -> dict[int, ChunkRow]:
    if not chunk_ids:
        return {}
    marks = ", ".join("?" * len(chunk_ids))
    # Only placeholders are added to the text; every value is bound.
    query = (
        "select chunk.id, chunk.file_id, file.path, chunk.line_start, chunk.line_end, "  # noqa: S608
        "chunk.content, chunk.language, symbol.name as symbol_name, chunk.symbol_kind "
        "from chunk join file on file.id = chunk.file_id "
        "left join symbol on symbol.id = chunk.symbol_id "
        f"where chunk.version_id = ? and chunk.id in ({marks})"
    )
    rows = connection.execute(query, (version_id, *chunk_ids)).fetchall()
    return {row["id"]: ChunkRow.model_validate(dict(row)) for row in rows}


def embedding_model(connection: sqlite3.Connection, version_id: int) -> str | None:
    row = connection.execute(
        "select embedding_model from repository_version where id = ?", (version_id,)
    ).fetchone()
    return None if row is None else row[0]


def file_contents(
    connection: sqlite3.Connection, version_id: int, file_ids: list[str]
) -> dict[str, str]:
    found: dict[str, str] = {}
    for file_id in file_ids:
        row = connection.execute(
            "select content from file where id = ? and version_id = ?", (file_id, version_id)
        ).fetchone()
        if row is not None and row["content"] is not None:
            found[file_id] = row["content"]
    return found


def line_counts(
    connection: sqlite3.Connection, version_id: int, paths: list[str]
) -> dict[str, int]:
    found: dict[str, int] = {}
    for path in paths:
        row = connection.execute(
            "select line_count from file where version_id = ? and path = ?", (version_id, path)
        ).fetchone()
        if row is not None and row["line_count"] is not None:
            found[path] = row["line_count"]
    return found


def endpoint_exists(connection: sqlite3.Connection, version_id: int, endpoint_id: str) -> bool:
    row = connection.execute(
        "select 1 from endpoint where id = ? and version_id = ?", (endpoint_id, version_id)
    ).fetchone()
    return row is not None
