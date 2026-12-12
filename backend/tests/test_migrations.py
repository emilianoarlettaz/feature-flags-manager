from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def test_environments_seeded(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT key, name FROM environment"))).all()
    assert {(r.key, r.name) for r in rows} == {("dev", "Development"), ("prod", "Production")}


async def test_outbox_partial_index_exists(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        indexdef = (
            await conn.execute(
                text("SELECT indexdef FROM pg_indexes WHERE indexname = :name"),
                {"name": "ix_outbox_event_unpublished"},
            )
        ).scalar_one()
    assert "WHERE (published_at IS NULL)" in indexdef
