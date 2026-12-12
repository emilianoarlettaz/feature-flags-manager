from typing import Annotated, Any

from fastapi import APIRouter, Path, Response, status

from app.adapters.http.dependencies import ActorDep, FlagServiceDep
from app.adapters.http.schemas import ErrorBody, FlagCreate, FlagRead, FlagToggle
from app.domain.validation import ENV_KEY_PATTERN
from app.observability import request_id_var

router = APIRouter(prefix="/flags", tags=["admin"])

EnvironmentKey = Annotated[str, Path(pattern=ENV_KEY_PATTERN)]

_NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorBody, "description": "Flag or environment not found"}
}


@router.get("", response_model=list[FlagRead])
async def list_flags(service: FlagServiceDep) -> list[FlagRead]:
    return [FlagRead.from_domain(f) for f in await service.list_flags()]


@router.post(
    "",
    response_model=FlagRead,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorBody, "description": "Key already exists"}},
)
async def create_flag(
    body: FlagCreate, response: Response, service: FlagServiceDep, actor: ActorDep
) -> FlagRead:
    flag = await service.create_flag(
        body.key, body.name, body.description, actor=actor, request_id=request_id_var.get()
    )
    response.headers["Location"] = f"/api/v1/flags/{flag.key}"
    return FlagRead.from_domain(flag)


@router.get("/{key}", response_model=FlagRead, responses=_NOT_FOUND)
async def get_flag(key: str, service: FlagServiceDep) -> FlagRead:
    return FlagRead.from_domain(await service.get_flag(key))


@router.patch(
    "/{key}/environments/{environment}",
    response_model=FlagRead,
    responses={
        **_NOT_FOUND,
        409: {"model": ErrorBody, "description": "Version conflict; details.current has the flag"},
    },
)
async def set_flag_state(
    key: str,
    environment: EnvironmentKey,
    body: FlagToggle,
    service: FlagServiceDep,
    actor: ActorDep,
) -> FlagRead:
    """Enable or disable a flag in one environment, using optimistic locking on `version`."""
    flag = await service.set_enabled(
        key,
        environment,
        body.enabled,
        body.version,
        actor=actor,
        request_id=request_id_var.get(),
    )
    return FlagRead.from_domain(flag)
