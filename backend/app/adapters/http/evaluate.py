import hashlib
import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, Path, Response, status
from fastapi.responses import JSONResponse

from app.adapters.http.dependencies import EvaluationServiceDep
from app.adapters.http.schemas import ErrorBody, FlagEvaluation, SnapshotRead
from app.domain.validation import ENV_KEY_PATTERN

router = APIRouter(prefix="/evaluate", tags=["evaluation"])

EnvironmentKey = Annotated[str, Path(pattern=ENV_KEY_PATTERN)]
CACHE_CONTROL = "max-age=5"
_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorBody}}


def _etag(flags: dict[str, bool]) -> str:
    digest = hashlib.sha256(json.dumps(flags, sort_keys=True).encode()).hexdigest()
    return f'"{digest[:16]}"'


def _matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    candidates = {tag.strip().removeprefix("W/") for tag in if_none_match.split(",")}
    return etag in candidates or "*" in candidates


@router.get(
    "/{environment}",
    response_model=SnapshotRead,
    responses={**_NOT_FOUND, 304: {"description": "Snapshot unchanged (ETag matched)"}},
)
async def evaluate_all(
    environment: EnvironmentKey,
    service: EvaluationServiceDep,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """Full snapshot for an environment: what an SDK downloads once and evaluates in memory."""
    flags = await service.snapshot(environment)
    etag = _etag(flags)
    headers = {"ETag": etag, "Cache-Control": CACHE_CONTROL}
    if _matches(if_none_match, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    body = SnapshotRead(environment=environment, flags=flags)
    return JSONResponse(body.model_dump(mode="json"), headers=headers)


@router.get("/{environment}/{key}", response_model=FlagEvaluation, responses=_NOT_FOUND)
async def evaluate_one(
    environment: EnvironmentKey, key: str, service: EvaluationServiceDep
) -> FlagEvaluation:
    return FlagEvaluation(key=key, enabled=await service.evaluate(environment, key))
