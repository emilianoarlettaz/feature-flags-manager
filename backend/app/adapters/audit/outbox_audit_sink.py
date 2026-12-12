from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.tables import OutboxEventRow
from app.domain.models import AuditEvent

AGGREGATE_TYPE = "feature_flag"


class OutboxAuditSink:
    """Writes audit events to the outbox table using the caller's session (same transaction).

    The event and the state change commit together or not at all, which avoids the dual-write
    problem of updating the database and publishing to a broker separately.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, event: AuditEvent) -> None:
        self._session.add(
            OutboxEventRow(
                aggregate_type=AGGREGATE_TYPE,
                aggregate_key=event.aggregate_key,
                event_type=event.event_type,
                payload=event.payload,
            )
        )
        await self._session.flush()
