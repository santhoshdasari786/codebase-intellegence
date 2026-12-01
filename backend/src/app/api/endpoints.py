from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.explorer import Cursor, Explorer, Limit
from app.api.schemas.endpoints import Endpoint, EndpointPage
from app.system.service import SUPPORTED_FRAMEWORKS

router = APIRouter(prefix="/repositories/{repository_id}", tags=["endpoints"])


@router.get("/endpoints")
async def list_endpoints(
    repository_id: UUID,
    explorer: Explorer,
    q: Annotated[str | None, Query(max_length=200, description="Part of a path or handler")] = None,
    method: Annotated[str | None, Query(max_length=10)] = None,
    cursor: Cursor = None,
    limit: Limit = 30,
) -> EndpointPage:
    page = await explorer.endpoints(repository_id, q or None, method or None, cursor, limit)
    return EndpointPage(
        items=[Endpoint.model_validate(item.model_dump()) for item in page.items],
        next_cursor=page.next_cursor,
        supported_frameworks=list(SUPPORTED_FRAMEWORKS),
    )
