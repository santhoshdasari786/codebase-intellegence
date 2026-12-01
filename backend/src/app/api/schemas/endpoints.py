from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.analysis.endpoints.models import Framework
from app.api.schemas.repositories import Page


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    framework: Framework
    method: str
    path: str
    resolved: bool
    handler: str | None
    file_id: UUID
    file_path: str
    line_start: int
    line_end: int


class EndpointPage(Page[Endpoint]):
    supported_frameworks: list[str]
