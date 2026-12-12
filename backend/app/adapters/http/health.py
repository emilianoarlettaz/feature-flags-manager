import logging
from typing import Any

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness probe: the process is up and serving requests."""
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    """Readiness probe.

    503 only when Postgres (the source of truth) is unreachable. A Redis outage reports
    "degraded" with 200, because evaluation fails open to Postgres and the replica can still serve.
    """
    container: Any = request.app.state.container
    checks = {"database": "ok", "cache": "ok"}
    try:
        async with container.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        logger.warning("readiness_check_failed", extra={"dependency": "database"}, exc_info=True)
        checks["database"] = "error"
    try:
        await container.redis.ping()
    except Exception:
        logger.warning("readiness_check_failed", extra={"dependency": "cache"}, exc_info=True)
        checks["cache"] = "error"

    if checks["database"] != "ok":
        status_code, overall = status.HTTP_503_SERVICE_UNAVAILABLE, "unavailable"
    elif checks["cache"] != "ok":
        status_code, overall = status.HTTP_200_OK, "degraded"
    else:
        status_code, overall = status.HTTP_200_OK, "ready"
    return JSONResponse(status_code=status_code, content={"status": overall, "checks": checks})
