"""Read the published version of a repository. Nothing here crosses repositories."""

import sqlite3
from collections.abc import Callable
from uuid import UUID

from pydantic import TypeAdapter

from app.analysis.dependencies.manifests import Scope
from app.analysis.parsers.base import SymbolKind
from app.core.cursor import decode_cursor, encode_cursor
from app.core.errors import AppError, ErrorCode
from app.explorer.models import (
    DependencyRecord,
    EndpointRecord,
    FileDetailRecord,
    FileNodeRecord,
    ImportRecord,
    RecordPage,
    SymbolRecord,
)
from app.repositories.service import RepositoryService
from app.storage import reads
from app.storage.database import Database

_FILE_POSITION = TypeAdapter(reads.FilePosition)
_NAME_POSITION = TypeAdapter(reads.NamePosition)


def _page[T, P](
    found: list[T], limit: int, position: Callable[[T], P], adapter: TypeAdapter[P]
) -> RecordPage[T]:
    shown = found[:limit]
    more = len(found) > limit
    return RecordPage(
        items=shown,
        next_cursor=encode_cursor(position(shown[-1]), adapter) if more else None,
    )


def _missing(what: str) -> AppError:
    return AppError(ErrorCode.NOT_FOUND, f"That {what} is not in this repository.")


class ExplorerService:
    def __init__(self, database: Database, repositories: RepositoryService) -> None:
        self._database = database
        self._repositories = repositories

    async def files(self, repository_id: UUID) -> list[FileNodeRecord]:
        return await self._read(
            repository_id, lambda connection, version: reads.file_nodes(connection, version)
        )

    async def file(self, repository_id: UUID, file_id: UUID) -> FileDetailRecord:
        found = await self._read(
            repository_id,
            lambda connection, version: reads.file_detail(connection, version, str(file_id)),
            item="file",
        )
        if found is None:
            raise _missing("file")
        return found

    async def symbols(
        self,
        repository_id: UUID,
        name: str,
        kind: SymbolKind | None,
        cursor: str | None,
        limit: int,
    ) -> RecordPage[SymbolRecord]:
        after = None if cursor is None else decode_cursor(cursor, _FILE_POSITION)
        found = await self._read(
            repository_id,
            lambda connection, version: reads.symbols_named(
                connection, version, name, kind, after, limit + 1
            ),
        )
        return _page(found, limit, lambda s: (s.path, s.line_start, s.id), _FILE_POSITION)

    async def endpoints(
        self,
        repository_id: UUID,
        text: str | None,
        method: str | None,
        cursor: str | None,
        limit: int,
    ) -> RecordPage[EndpointRecord]:
        after = None if cursor is None else decode_cursor(cursor, _FILE_POSITION)
        found = await self._read(
            repository_id,
            lambda connection, version: reads.endpoints(
                connection, version, text, method, after, limit + 1
            ),
        )
        return _page(found, limit, lambda e: (e.file_path, e.line_start, e.id), _FILE_POSITION)

    async def dependencies(
        self,
        repository_id: UUID,
        text: str | None,
        scope: Scope | None,
        cursor: str | None,
        limit: int,
    ) -> RecordPage[DependencyRecord]:
        after = None if cursor is None else decode_cursor(cursor, _NAME_POSITION)
        found = await self._read(
            repository_id,
            lambda connection, version: reads.dependencies(
                connection, version, text, scope, after, limit + 1
            ),
        )
        page = _page(found, limit, lambda item: item[0], _NAME_POSITION)
        return RecordPage(items=[item[1] for item in page.items], next_cursor=page.next_cursor)

    async def dependency_importers(
        self, repository_id: UUID, dependency_id: UUID, cursor: str | None, limit: int
    ) -> RecordPage[ImportRecord]:
        after = None if cursor is None else decode_cursor(cursor, _FILE_POSITION)

        def read(
            connection: sqlite3.Connection, version: int
        ) -> list[tuple[reads.FilePosition, ImportRecord]]:
            if not reads.has_dependency(connection, version, str(dependency_id)):
                raise _missing("dependency")
            return reads.importers_of_dependency(
                connection, version, str(dependency_id), after, limit + 1
            )

        found = await self._read(repository_id, read, item="dependency")
        page = _page(found, limit, lambda item: item[0], _FILE_POSITION)
        return RecordPage(items=[item[1] for item in page.items], next_cursor=page.next_cursor)

    async def relationships(
        self, repository_id: UUID, file_id: UUID
    ) -> tuple[list[ImportRecord], list[ImportRecord]]:
        """What a file imports, and what imports it."""

        def read(
            connection: sqlite3.Connection, version: int
        ) -> tuple[list[ImportRecord], list[ImportRecord]]:
            if reads.file_detail(connection, version, str(file_id)) is None:
                raise _missing("file")
            return (
                reads.imports_of_file(connection, version, str(file_id)),
                reads.importers_of_file(connection, version, str(file_id)),
            )

        return await self._read(repository_id, read, item="file")

    async def _read[T](
        self,
        repository_id: UUID,
        query: Callable[[sqlite3.Connection, int], T],
        *,
        item: str | None = None,
    ) -> T:
        """Run a query against the version that is published at this moment.

        `item` names the single thing asked for: without a version it does not exist.
        """

        version = (await self._repositories.get(repository_id)).current_version
        if version is None:
            raise _missing(item) if item else AppError(ErrorCode.REPOSITORY_NOT_READY)
        return await self._database.run(lambda connection: query(connection, version.id))
