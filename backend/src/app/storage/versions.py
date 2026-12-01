"""Create, publish and delete versions, including their search rows.

Callers own the transaction, so a version changes all at once or not at all.
"""

import sqlite3
from datetime import datetime
from uuid import UUID

from app.repositories.models import JobRecord, VersionSummaryData
from app.storage.keywords import SqliteKeywordIndex
from app.storage.repositories import format_time
from app.storage.vectors import SqliteVectorIndex

_VECTORS = SqliteVectorIndex()
_KEYWORDS = SqliteKeywordIndex()


def create_staging_version(
    connection: sqlite3.Connection, job: JobRecord, revision: str, model: str, dimensions: int
) -> int:
    """A version that searches and views cannot see until it is published."""

    row = connection.execute(
        "insert into repository_version (repository_id, status, revision, embedding_model, "
        "embedding_dimensions) values (?, 'staging', ?, ?, ?) returning id",
        (str(job.repository_id), revision, model, dimensions),
    ).fetchone()
    connection.execute(
        "update ingestion_job set version_id = ? where id = ?", (row["id"], str(job.id))
    )
    return int(row["id"])


def delete_versions(connection: sqlite3.Connection, version_ids: list[int]) -> None:
    for version_id in version_ids:
        # The search rows are found through the pieces, so they go first.
        _VECTORS.delete(connection, version_id)
        _KEYWORDS.delete(connection, version_id)
        connection.execute(
            "update repository set current_version_id = null where current_version_id = ?",
            (version_id,),
        )
        connection.execute("delete from repository_version where id = ?", (version_id,))


def _versions(connection: sqlite3.Connection, repository_id: str) -> list[int]:
    rows = connection.execute(
        "select id from repository_version where repository_id = ?", (repository_id,)
    )
    return [row[0] for row in rows.fetchall()]


def publish(
    connection: sqlite3.Connection,
    repository_id: UUID,
    version_id: int,
    summary: VersionSummaryData,
    moment: datetime,
) -> None:
    """Switch to the new version and remove the previous one."""

    stamp = format_time(moment)
    connection.execute(
        "update repository_version set status = 'current', indexed_at = ?, summary = ? "
        "where id = ?",
        (stamp, summary.model_dump_json(), version_id),
    )
    connection.execute(
        "update repository set current_version_id = ?, updated_at = ?, "
        # A ZIP is identified by the content that is published.
        "source_key = case source_type when 'zip' then "
        "(select revision from repository_version where id = ?) else source_key end "
        "where id = ?",
        (version_id, stamp, version_id, str(repository_id)),
    )
    old = [v for v in _versions(connection, str(repository_id)) if v != version_id]
    delete_versions(connection, old)


def remove_staging_versions(
    connection: sqlite3.Connection, repository_id: UUID | None = None
) -> None:
    target = None if repository_id is None else str(repository_id)
    rows = connection.execute(
        "select id from repository_version where status = 'staging' "
        "and (? is null or repository_id = ?)",
        (target, target),
    )
    delete_versions(connection, [row[0] for row in rows.fetchall()])


def delete_repository(connection: sqlite3.Connection, repository_id: UUID | str) -> None:
    """Remove every row of a repository, search rows included. Jobs follow by cascade."""

    delete_versions(connection, _versions(connection, str(repository_id)))
    connection.execute("delete from repository where id = ?", (str(repository_id),))
