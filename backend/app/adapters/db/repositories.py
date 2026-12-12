"""Postgres repositories. All SQL goes through SQLAlchemy expressions with bound parameters."""

from collections.abc import Sequence

from sqlalchemy import func, insert, literal, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from app.adapters.db.tables import EnvironmentRow, FeatureFlagRow, FlagStateRow
from app.domain.errors import FlagAlreadyExists
from app.domain.models import Environment, Flag, FlagState

UNIQUE_VIOLATION = "23505"


class SqlEnvironmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[Environment]:
        rows = await self._session.execute(
            select(
                col(EnvironmentRow.id), col(EnvironmentRow.key), col(EnvironmentRow.name)
            ).order_by(col(EnvironmentRow.id))
        )
        return [Environment(id=r.id, key=r.key, name=r.name) for r in rows]

    async def get(self, key: str) -> Environment | None:
        row = (
            await self._session.execute(
                select(
                    col(EnvironmentRow.id), col(EnvironmentRow.key), col(EnvironmentRow.name)
                ).where(col(EnvironmentRow.key) == key)
            )
        ).first()
        return Environment(id=row.id, key=row.key, name=row.name) if row else None


class SqlFlagRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[Flag]:
        return await self._load()

    async def get(self, key: str) -> Flag | None:
        flags = await self._load(key)
        return flags[0] if flags else None

    async def add(self, key: str, name: str, description: str) -> Flag:
        try:
            flag_id = (
                await self._session.execute(
                    insert(FeatureFlagRow)
                    .values(key=key, name=name, description=description)
                    .returning(col(FeatureFlagRow.id))
                )
            ).scalar_one()
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == UNIQUE_VIOLATION:
                raise FlagAlreadyExists(key) from exc
            raise

        # One disabled state per existing environment: INSERT ... SELECT FROM environment.
        await self._session.execute(
            insert(FlagStateRow).from_select(
                ["flag_id", "environment_id"],
                select(literal(flag_id), col(EnvironmentRow.id)),
            )
        )
        flag = await self.get(key)
        assert flag is not None  # noqa: S101 - inserted in this transaction
        return flag

    async def set_enabled(
        self, key: str, environment_key: str, enabled: bool, expected_version: int
    ) -> bool:
        flag_id = (
            select(col(FeatureFlagRow.id)).where(col(FeatureFlagRow.key) == key).scalar_subquery()
        )
        env_id = (
            select(col(EnvironmentRow.id))
            .where(col(EnvironmentRow.key) == environment_key)
            .scalar_subquery()
        )
        result = await self._session.execute(
            update(FlagStateRow)
            .where(
                col(FlagStateRow.flag_id) == flag_id,
                col(FlagStateRow.environment_id) == env_id,
                col(FlagStateRow.version) == expected_version,
            )
            .values(enabled=enabled, version=col(FlagStateRow.version) + 1, updated_at=func.now())
            .returning(col(FlagStateRow.flag_id))
        )
        if result.first() is None:
            return False
        await self._session.execute(
            update(FeatureFlagRow)
            .where(col(FeatureFlagRow.key) == key)
            .values(updated_at=func.now())
        )
        return True

    async def _load(self, key: str | None = None) -> list[Flag]:
        # Column selects (not ORM entities) so we always read fresh values, never the identity map.
        flag_query = select(
            col(FeatureFlagRow.id),
            col(FeatureFlagRow.key),
            col(FeatureFlagRow.name),
            col(FeatureFlagRow.description),
            col(FeatureFlagRow.created_at),
            col(FeatureFlagRow.updated_at),
        ).order_by(col(FeatureFlagRow.key))
        if key is not None:
            flag_query = flag_query.where(col(FeatureFlagRow.key) == key)
        flag_rows = (await self._session.execute(flag_query)).all()
        if not flag_rows:
            return []

        states = await self._load_states([r.id for r in flag_rows])
        return [
            Flag(
                id=r.id,
                key=r.key,
                name=r.name,
                description=r.description,
                created_at=r.created_at,
                updated_at=r.updated_at,
                states=states.get(r.id, {}),
            )
            for r in flag_rows
        ]

    async def _load_states(self, flag_ids: Sequence[int]) -> dict[int, dict[str, FlagState]]:
        query = (
            select(
                col(FlagStateRow.flag_id),
                col(EnvironmentRow.key),
                col(FlagStateRow.enabled),
                col(FlagStateRow.version),
                col(FlagStateRow.updated_at),
            )
            .join(EnvironmentRow, col(EnvironmentRow.id) == col(FlagStateRow.environment_id))
            .where(col(FlagStateRow.flag_id).in_(flag_ids))
        )
        states: dict[int, dict[str, FlagState]] = {}
        for r in (await self._session.execute(query)).all():
            states.setdefault(r.flag_id, {})[r.key] = FlagState(
                environment_key=r.key,
                enabled=r.enabled,
                version=r.version,
                updated_at=r.updated_at,
            )
        return states
