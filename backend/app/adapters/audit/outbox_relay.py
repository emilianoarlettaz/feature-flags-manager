"""Background worker that drains the transactional outbox.

Semantics are at-least-once: an event can be delivered twice if the process dies between
publishing and committing `published_at`, so consumers must deduplicate by event `id`.
Per-flag ordering is preserved by using the flag key (`aggregate_key`) as the partition key.
`FOR UPDATE SKIP LOCKED` lets several API replicas run the relay concurrently without
processing the same row twice.
"""

import asyncio
import logging

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlmodel import col

from app.adapters.db.tables import OutboxEventRow

logger = logging.getLogger(__name__)

TOPIC = "feature-flags.audit"


class OutboxRelay:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        interval_seconds: float,
        batch_size: int = 100,
    ) -> None:
        self._session_factory = session_factory
        self._interval = interval_seconds
        self._batch_size = batch_size

    async def relay_once(self) -> int:
        """Publish one batch of pending events. Returns how many were published."""
        async with self._session_factory() as session, session.begin():
            rows = (
                await session.execute(
                    select(
                        col(OutboxEventRow.id),
                        col(OutboxEventRow.aggregate_key),
                        col(OutboxEventRow.event_type),
                    )
                    .where(col(OutboxEventRow.published_at).is_(None))
                    .order_by(col(OutboxEventRow.created_at))
                    .limit(self._batch_size)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            if not rows:
                return 0

            for row in rows:
                # TODO: replace with a Kafka producer (key=aggregate_key) or move to CDC with
                # Debezium reading this table; the API and the outbox schema stay the same.
                logger.info(
                    "would_publish",
                    extra={
                        "topic": TOPIC,
                        "key": row.aggregate_key,
                        "event_id": str(row.id),
                        "event_type": row.event_type,
                    },
                )

            await session.execute(
                update(OutboxEventRow)
                .where(col(OutboxEventRow.id).in_([row.id for row in rows]))
                .values(published_at=func.now())
            )
        logger.info("outbox_relayed", extra={"count": len(rows)})
        return len(rows)

    async def run_forever(self) -> None:
        while True:
            try:
                await self.relay_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("outbox_relay_failed")
            await asyncio.sleep(self._interval)
