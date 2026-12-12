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
    """Readiness probe: dependencies are reachable. 503 tells the load balancer to back off."""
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

    ready = all(value == "ok" for value in checks.values())
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "ready" if ready else "unavailable", "checks": checks},
    )
