from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import get_system_service
from app.api.schemas.system import Health, Readiness, SystemInfo
from app.system.service import SystemService

router = APIRouter(tags=["system"])
Service = Annotated[SystemService, Depends(get_system_service)]


@router.get("/health")
async def health() -> Health:
    return Health(status="ok")


@router.get("/ready", responses={503: {"model": Readiness}})
def ready(service: Service, response: Response) -> Readiness:
    # A plain function: FastAPI runs it on a worker thread, away from the event loop.
    result = service.readiness()
    if not result.ready:
        response.status_code = 503
    return result


@router.get("/system")
def system(service: Service) -> SystemInfo:
    return service.info()
