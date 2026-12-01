"""Declared dependencies and the imports between files and packages."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.analysis.dependencies.manifests import Scope
from app.api.explorer import Cursor, Explorer, Limit
from app.api.schemas.packages import Dependency, ImportRef, Relationships
from app.api.schemas.repositories import Page
from app.explorer.models import ImportRecord

router = APIRouter(prefix="/repositories/{repository_id}", tags=["dependencies"])


def _references(items: list[ImportRecord]) -> list[ImportRef]:
    return [ImportRef.model_validate(item.model_dump()) for item in items]


@router.get("/dependencies")
async def list_dependencies(
    repository_id: UUID,
    explorer: Explorer,
    q: Annotated[str | None, Query(max_length=200, description="Part of a name")] = None,
    scope: Scope | None = None,
    cursor: Cursor = None,
    limit: Limit = 30,
) -> Page[Dependency]:
    page = await explorer.dependencies(repository_id, q or None, scope, cursor, limit)
    return Page[Dependency](
        items=[Dependency.model_validate(item.model_dump()) for item in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/dependencies/{dependency_id}/files")
async def list_dependency_files(
    repository_id: UUID,
    dependency_id: UUID,
    explorer: Explorer,
    cursor: Cursor = None,
    limit: Limit = 30,
) -> Page[ImportRef]:
    page = await explorer.dependency_importers(repository_id, dependency_id, cursor, limit)
    return Page[ImportRef](items=_references(page.items), next_cursor=page.next_cursor)


@router.get("/files/{file_id}/relationships")
async def get_relationships(
    repository_id: UUID, file_id: UUID, explorer: Explorer
) -> Relationships:
    imports, imported_by = await explorer.relationships(repository_id, file_id)
    return Relationships(imports=_references(imports), imported_by=_references(imported_by))
