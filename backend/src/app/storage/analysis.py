"""SQL for what analysis finds. Callers own the connection and transaction."""

import sqlite3
from collections.abc import Iterator
from uuid import uuid4

from app.analysis.repository import RepositoryAnalysis, SourceFile


def count_indexed(connection: sqlite3.Connection, version_id: int) -> int:
    row = connection.execute(
        "select count(*) from file where version_id = ? and status = 'indexed'", (version_id,)
    ).fetchone()
    return int(row[0])


def source_files(connection: sqlite3.Connection, version_id: int) -> Iterator[SourceFile]:
    """Indexed files one at a time, so their content is not all held at once."""

    rows = connection.execute(
        "select path, language, kind, content from file "
        "where version_id = ? and status = 'indexed' order by path",
        (version_id,),
    )
    for row in rows:
        yield SourceFile(
            path=row["path"],
            language=row["language"],
            kind=row["kind"],
            content=row["content"],
        )


def save_analysis(
    connection: sqlite3.Connection, version_id: int, analysis: RepositoryAnalysis
) -> None:
    files = {
        row["path"]: row["id"]
        for row in connection.execute(
            "select id, path from file where version_id = ?", (version_id,)
        )
    }
    connection.executemany(
        "update file set parse_status = ? where id = ?",
        [(status, files[path]) for path, status in analysis.statuses.items()],
    )

    for path, symbols in analysis.symbols.items():
        ids = [str(uuid4()) for _ in symbols]
        connection.executemany(
            "insert into symbol (id, version_id, file_id, name, qualified_name, kind, "
            "parent_id, signature, line_start, line_end) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    ids[position],
                    version_id,
                    files[path],
                    item.name,
                    item.qualified_name,
                    item.kind,
                    None if item.parent is None else ids[item.parent],
                    item.signature,
                    item.line_start,
                    item.line_end,
                )
                for position, item in enumerate(symbols)
            ],
        )

    dependency_ids = [str(uuid4()) for _ in analysis.dependencies]
    connection.executemany(
        'insert into dependency (id, version_id, name, normalized_name, ecosystem, "constraint", '
        "scope, manifest_file_id, line_start, line_end) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                dependency_ids[position],
                version_id,
                item.name,
                item.normalized_name,
                item.ecosystem,
                item.constraint,
                item.scope,
                files[item.manifest],
                item.line_start,
                item.line_end,
            )
            for position, item in enumerate(analysis.dependencies)
        ],
    )
    connection.executemany(
        "insert into endpoint (id, version_id, file_id, framework, method, path, resolved, "
        "handler, line_start, line_end) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                str(uuid4()),
                version_id,
                files[item.file],
                item.framework,
                item.method,
                item.path,
                int(item.resolved),
                item.handler,
                item.line_start,
                item.line_end,
            )
            for item in analysis.endpoints
        ],
    )
    connection.executemany(
        "insert into import_edge (id, version_id, file_id, raw_target, target_file_id, "
        "dependency_id, resolution, line_start, line_end) values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                str(uuid4()),
                version_id,
                files[edge.file],
                edge.raw_target,
                None if edge.target_file is None else files[edge.target_file],
                None if edge.dependency is None else dependency_ids[edge.dependency],
                edge.resolution,
                edge.line_start,
                edge.line_end,
            )
            for edge in analysis.imports
        ],
    )
