from typing import Annotated

from fastapi import Depends, Header, Request

from app.application.evaluation_service import EvaluationService
from app.application.flag_service import FlagService

ACTOR_MAX_LENGTH = 100


def get_flag_service(request: Request) -> FlagService:
    service: FlagService = request.app.state.container.flag_service
    return service


def get_evaluation_service(request: Request) -> EvaluationService:
    service: EvaluationService = request.app.state.container.evaluation_service
    return service


def get_actor(x_actor: Annotated[str | None, Header()] = None) -> str:
    # No auth in this iteration: the actor is self-declared. In production it comes from the
    # verified token (sub/email) and this header is ignored.
    actor = (x_actor or "").strip()[:ACTOR_MAX_LENGTH]
    return actor or "anonymous"


FlagServiceDep = Annotated[FlagService, Depends(get_flag_service)]
EvaluationServiceDep = Annotated[EvaluationService, Depends(get_evaluation_service)]
ActorDep = Annotated[str, Depends(get_actor)]
