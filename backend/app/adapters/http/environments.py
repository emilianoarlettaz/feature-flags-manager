from fastapi import APIRouter

from app.adapters.http.dependencies import FlagServiceDep
from app.adapters.http.schemas import EnvironmentRead

router = APIRouter(prefix="/environments", tags=["admin"])


@router.get("", response_model=list[EnvironmentRead])
async def list_environments(service: FlagServiceDep) -> list[EnvironmentRead]:
    return [EnvironmentRead.from_domain(e) for e in await service.list_environments()]
