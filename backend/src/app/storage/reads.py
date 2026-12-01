"""Queries behind the explorers. Every one is limited to a single version.

Paged queries take the sort position of the last row seen and return one row more
than asked, so the caller can tell whether another page follows.
"""

import sqlite3
from typing import cast

from app.analysis.dependencies.manifests import Scope
from app.analysis.parsers.base import SymbolKind
from app.explorer.models import (
    DependencyRecord,
    EndpointRecord,
    FileDetailRecord,
    FileNodeRecord,
    ImportRecord,
    SymbolRecord,
)

# A position in a paged list: path, line and id, or name, path and id.
FilePosition = tuple[str, int, str]
NamePosition = tuple[str, str, str]

_SYMBOLS = (
    "select symbol.id, symbol.name, symbol.qualified_name, symbol.kind, symbol.file_id, "
    "file.path, symbol.line_start, symbol.line_end from symbol "
    "join file on file.id = symbol.file_id where symbol.version_id = ?"
)
_IMPORTS = (
    "select edge.id as edge_id, edge.file_id, file.path, edge.line_start, edge.line_end, "
    "edge.raw_target, edge.resolution, edge.target_file_id, target.path as target_path "
    "from import_edge as edge join file on file.id = edge.file_id "
    "left join file as target on target.id = edge.target_file_id where edge.version_id = ?"
)


def _values(row: sqlite3.Row) -> dict[str, object]:
    return {key: cast("object", row[key]) for key in row.keys()}  # noqa: SIM118 - Row is not a dict


def file_nodes(connection: sqlite3.Connection, version_id: int) -> list[FileNodeRecord]:
    rows = connection.execute(
        "select id, path, language, parse_status from file "
        "where version_id = ? and status = 'indexed' order by path",
        (version_id,),
    )
    return [FileNodeRecord.model_validate(_values(row)) for row in rows.fetchall()]


def file_detail(
    connection: sqlite3.Connection, version_id: int, file_id: str
) -> FileDetailRecord | None:
    row = connection.execute(
        "select id, path, language, parse_status, content, line_count, redaction_count "
        "from file where version_id = ? and id = ? and status = 'indexed'",
        (version_id, file_id),
    ).fetchone()
    if row is None:
        return None
    symbols = connection.execute(
        f"{_SYMBOLS} and symbol.file_id = ? "
        "order by symbol.line_start, symbol.line_end desc, symbol.id",
        (version_id, file_id),
    ).fetchall()
    return FileDetailRecord.model_validate(
        {**_values(row), "symbols": [SymbolRecord.model_validate(_values(s)) for s in symbols]}
    )


def symbols_named(
    connection: sqlite3.Connection,
    version_id: int,
    name: str,
    kind: SymbolKind | None,
    after: FilePosition | None,
    limit: int,
) -> list[SymbolRecord]:
    path, line, symbol_id = after or (None, None, None)
    rows = connection.execute(
        f"{_SYMBOLS} and (symbol.name = ? collate nocase "
        "or symbol.qualified_name = ? collate nocase) "
        "and (? is null or symbol.kind = ?) "
        "and (? is null or (file.path, symbol.line_start, symbol.id) > (?, ?, ?)) "
        "order by file.path, symbol.line_start, symbol.id limit ?",
        (version_id, name, name, kind, kind, path, path, line, symbol_id, limit),
    )
    return [SymbolRecord.model_validate(_values(row)) for row in rows.fetchall()]


def endpoints(
    connection: sqlite3.Connection,
    version_id: int,
    text: str | None,
    method: str | None,
    after: FilePosition | None,
    limit: int,
) -> list[EndpointRecord]:
    path, line, endpoint_id = after or (None, None, None)
    rows = connection.execute(
        "select endpoint.id, framework, method, endpoint.path, resolved, handler, file_id, "
        "file.path as file_path, line_start, line_end from endpoint "
        "join file on file.id = endpoint.file_id where endpoint.version_id = ? "
        "and (? is null or instr(lower(endpoint.path), lower(?)) > 0 "
        "or instr(lower(coalesce(handler, '')), lower(?)) > 0) "
        "and (? is null or method = upper(?)) "
        "and (? is null or (file.path, line_start, endpoint.id) > (?, ?, ?)) "
        "order by file.path, line_start, endpoint.id limit ?",
        (version_id, text, text, text, method, method, path, path, line, endpoint_id, limit),
    )
    return [EndpointRecord.model_validate(_values(row)) for row in rows.fetchall()]


def dependencies(
    connection: sqlite3.Connection,
    version_id: int,
    text: str | None,
    scope: Scope | None,
    after: NamePosition | None,
    limit: int,
) -> list[tuple[NamePosition, DependencyRecord]]:
    name, manifest, dependency_id = after or (None, None, None)
    rows = connection.execute(
        'select dependency.id, name, ecosystem, "constraint", scope, file.path as '
        "manifest_path, manifest_file_id, line_start, line_end, normalized_name "
        "from dependency join file on file.id = dependency.manifest_file_id "
        "where dependency.version_id = ? "
        "and (? is null or instr(lower(name), lower(?)) > 0 "
        "or instr(normalized_name, lower(?)) > 0) "
        "and (? is null or scope = ?) "
        "and (? is null or (normalized_name, file.path, dependency.id) > (?, ?, ?)) "
        "order by normalized_name, file.path, dependency.id limit ?",
        (version_id, text, text, text, scope, scope, name, name, manifest, dependency_id, limit),
    )
    found: list[tuple[NamePosition, DependencyRecord]] = []
    for row in rows.fetchall():
        values = _values(row)
        position = (str(values.pop("normalized_name")), row["manifest_path"], row["id"])
        found.append((position, DependencyRecord.model_validate(values)))
    return found


def has_dependency(connection: sqlite3.Connection, version_id: int, dependency_id: str) -> bool:
    row = connection.execute(
        "select 1 from dependency where version_id = ? and id = ?", (version_id, dependency_id)
    ).fetchone()
    return row is not None


def _import(row: sqlite3.Row) -> ImportRecord:
    values = _values(row)
    del values["edge_id"]
    return ImportRecord.model_validate(values)


def importers_of_dependency(
    connection: sqlite3.Connection,
    version_id: int,
    dependency_id: str,
    after: FilePosition | None,
    limit: int,
) -> list[tuple[FilePosition, ImportRecord]]:
    path, line, edge_id = after or (None, None, None)
    rows = connection.execute(
        f"{_IMPORTS} and edge.dependency_id = ? "
        "and (? is null or (file.path, edge.line_start, edge.id) > (?, ?, ?)) "
        "order by file.path, edge.line_start, edge.id limit ?",
        (version_id, dependency_id, path, path, line, edge_id, limit),
    )
    return [
        ((row["path"], row["line_start"], row["edge_id"]), _import(row)) for row in rows.fetchall()
    ]


def imports_of_file(
    connection: sqlite3.Connection, version_id: int, file_id: str
) -> list[ImportRecord]:
    rows = connection.execute(
        f"{_IMPORTS} and edge.file_id = ? order by edge.line_start, edge.raw_target, target.path",
        (version_id, file_id),
    )
    return [_import(row) for row in rows.fetchall()]


def importers_of_file(
    connection: sqlite3.Connection, version_id: int, file_id: str
) -> list[ImportRecord]:
    rows = connection.execute(
        f"{_IMPORTS} and edge.target_file_id = ? order by file.path, edge.line_start",
        (version_id, file_id),
    )
    return [_import(row) for row in rows.fetchall()]
