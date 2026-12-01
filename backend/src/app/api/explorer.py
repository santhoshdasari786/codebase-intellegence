"""Read-only views of an indexed repository."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.repositories import Service
from app.api.schemas.explorer import SkippedFile
from app.api.schemas.repositories import Page
from app.repositories.models import SkipReason

router = APIRouter(prefix="/repositories/{repository_id}", tags=["explorer"])


@router.get("/skipped-files")
async def list_skipped_files(
    repository_id: UUID,
    service: Service,
    reason: SkipReason | None = None,
    cursor: Annotated[str | None, Query(max_length=8000)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> Page[SkippedFile]:
    page = await service.skipped_files(repository_id, reason, cursor, limit)
    return Page[SkippedFile](
        items=[SkippedFile(path=item.path, reason=item.reason) for item in page.items],
        next_cursor=page.next_cursor,
    )
