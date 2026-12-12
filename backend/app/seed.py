"""Idempotent sample data, created through the service so it also produces audit events.

Run with: python -m app.seed
"""

import asyncio
import logging

from app.application.flag_service import FlagService
from app.config import get_settings
from app.container import build_container
from app.domain.errors import FlagAlreadyExists
from app.observability import configure_logging

logger = logging.getLogger(__name__)

SEED_ACTOR = "seed"

SAMPLE_FLAGS: list[tuple[str, str, str]] = [
    ("new-checkout", "New checkout", "Redesigned checkout flow with saved payment methods."),
    ("dark-mode", "Dark mode", "Dark theme for the customer dashboard."),
    (
        "ai-search-assistant",
        "AI search assistant",
        "LLM-powered search suggestions. Kill switch for the AI feature.",
    ),
    ("beta-dashboard", "Beta dashboard", "New analytics dashboard for beta customers."),
]


async def seed(service: FlagService) -> int:
    """Create any missing sample flag. Returns how many were created."""
    existing = {flag.key for flag in await service.list_flags()}
    created = 0
    for key, name, description in SAMPLE_FLAGS:
        if key in existing:
            continue
        try:
            await service.create_flag(key, name, description, actor=SEED_ACTOR, request_id=None)
            created += 1
        except FlagAlreadyExists:
            pass  # Another replica seeded it concurrently.
    return created


async def _main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    container = build_container(settings)
    try:
        created = await seed(container.flag_service)
        logger.info("seed_completed", extra={"flags_created": created})
    finally:
        await container.close()


if __name__ == "__main__":
    asyncio.run(_main())
