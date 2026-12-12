from fastapi import FastAPI

from app.adapters.http import health
from app.config import Settings, get_settings
from app.observability import RequestIdMiddleware, configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Feature Flag Manager", version="0.1.0")
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health.router)
    return app


app = create_app()
