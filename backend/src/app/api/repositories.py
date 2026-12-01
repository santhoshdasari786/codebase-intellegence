from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import Container, get_container, get_repository_service
from app.api.schemas.repositories import (
    GitHubRepositoryCreate,
    Page,
    Repository,
    repository_page,
)
from app.api.uploads import zip_form
from app.repositories.service import RepositoryService

router = APIRouter(prefix="/repositories", tags=["repositories"])
Service = Annotated[RepositoryService, Depends(get_repository_service)]

# The upload is read by hand, to cap its size, so the form is described here.
# `Any` because OpenAPI fragments are free-form JSON.
_ZIP_REQUEST: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "name": {"type": "string", "maxLength": 200},
                    },
                }
            }
        },
    }
}


@router.get("")
async def list_repositories(
    service: Service,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> Page[Repository]:
    return repository_page(await service.list_page(cursor, limit))


@router.post("/github", status_code=202)
async def add_github_repository(body: GitHubRepositoryCreate, service: Service) -> Repository:
    return Repository.from_detail(await service.create_github(body.url, body.ref))


@router.post("/zip", status_code=202, openapi_extra=_ZIP_REQUEST)
async def add_zip_repository(
    request: Request,
    service: Service,
    container: Annotated[Container, Depends(get_container)],
) -> Repository:
    async with zip_form(request, container.settings.max_zip_bytes) as form:
        return Repository.from_detail(await service.create_zip(form.file, form.name))


@router.get("/{repository_id}")
async def get_repository(repository_id: UUID, service: Service) -> Repository:
    return Repository.from_detail(await service.get(repository_id))


@router.delete("/{repository_id}", status_code=204)
async def delete_repository(repository_id: UUID, service: Service) -> None:
    await service.delete(repository_id)


@router.post("/{repository_id}/reindex", status_code=202)
async def reindex_github_repository(repository_id: UUID, service: Service) -> Repository:
    return Repository.from_detail(await service.reindex_github(repository_id))


@router.post("/{repository_id}/reindex/zip", status_code=202, openapi_extra=_ZIP_REQUEST)
async def reindex_zip_repository(
    repository_id: UUID,
    request: Request,
    service: Service,
    container: Annotated[Container, Depends(get_container)],
) -> Repository:
    async with zip_form(request, container.settings.max_zip_bytes) as form:
        return Repository.from_detail(await service.reindex_zip(repository_id, form.file))
