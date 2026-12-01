"""Files, symbols and skipped files of an indexed repository."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.analysis.parsers.base import SymbolKind
from app.api.dependencies import get_explorer_service
from app.api.repositories import Service
from app.api.schemas.explorer import FileDetail, FileNode, FileTree, SkippedFile, Symbol
from app.api.schemas.repositories import Page
from app.explorer.service import ExplorerService
from app.repositories.models import SkipReason

router = APIRouter(prefix="/repositories/{repository_id}", tags=["explorer"])
Explorer = Annotated[ExplorerService, Depends(get_explorer_service)]
Cursor = Annotated[str | None, Query(max_length=8000)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/files")
async def list_files(repository_id: UUID, explorer: Explorer) -> FileTree:
    found = await explorer.files(repository_id)
    return FileTree(files=[FileNode.model_validate(item.model_dump()) for item in found])


@router.get("/files/{file_id}")
async def get_file(repository_id: UUID, file_id: UUID, explorer: Explorer) -> FileDetail:
    return FileDetail.model_validate((await explorer.file(repository_id, file_id)).model_dump())


@router.get("/symbols")
async def search_symbols(
    repository_id: UUID,
    explorer: Explorer,
    q: Annotated[str, Query(min_length=1, max_length=200, description="An exact name")],
    kind: SymbolKind | None = None,
    cursor: Cursor = None,
    limit: Limit = 30,
) -> Page[Symbol]:
    page = await explorer.symbols(repository_id, q, kind, cursor, limit)
    return Page[Symbol](
        items=[Symbol.model_validate(item.model_dump()) for item in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/skipped-files")
async def list_skipped_files(
    repository_id: UUID,
    service: Service,
    reason: SkipReason | None = None,
    cursor: Cursor = None,
    limit: Limit = 30,
) -> Page[SkippedFile]:
    page = await service.skipped_files(repository_id, reason, cursor, limit)
    return Page[SkippedFile](
        items=[SkippedFile(path=item.path, reason=item.reason) for item in page.items],
        next_cursor=page.next_cursor,
    )
