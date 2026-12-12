"""SQLModel tables (persistence adapter), mapped to domain dataclasses by repositories."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.domain.validation import DESCRIPTION_MAX_LENGTH, KEY_MAX_LENGTH, NAME_MAX_LENGTH


def _timestamp(nullable: bool = False) -> Any:
    return Field(
        default=None,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": None if nullable else func.now()},
        nullable=nullable,
    )


class EnvironmentRow(SQLModel, table=True):
    __tablename__ = "environment"

    id: int | None = Field(default=None, primary_key=True)
    key: str = Field(max_length=32, unique=True)
    name: str = Field(max_length=NAME_MAX_LENGTH)
    created_at: datetime | None = _timestamp()


class FeatureFlagRow(SQLModel, table=True):
    __tablename__ = "feature_flag"
    __table_args__ = (
        CheckConstraint("key ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="ck_feature_flag_key_format"),
    )

    id: int | None = Field(default=None, primary_key=True)
    key: str = Field(max_length=KEY_MAX_LENGTH, unique=True)
    name: str = Field(max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)
    created_at: datetime | None = _timestamp()
    updated_at: datetime | None = _timestamp()


class FlagStateRow(SQLModel, table=True):
    __tablename__ = "flag_state"

    flag_id: int = Field(
        sa_column=Column(
            Integer, ForeignKey("feature_flag.id", ondelete="CASCADE"), primary_key=True
        )
    )
    environment_id: int = Field(
        sa_column=Column(
            Integer, ForeignKey("environment.id", ondelete="CASCADE"), primary_key=True
        )
    )
    enabled: bool = Field(default=False, sa_column_kwargs={"server_default": text("false")})
    version: int = Field(default=1, sa_column_kwargs={"server_default": text("1")})
    updated_at: datetime | None = _timestamp()


class OutboxEventRow(SQLModel, table=True):
    __tablename__ = "outbox_event"
    __table_args__ = (
        Index(
            "ix_outbox_event_unpublished",
            "created_at",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    aggregate_type: str = Field(max_length=64)
    aggregate_key: str = Field(max_length=KEY_MAX_LENGTH)
    event_type: str = Field(max_length=64)
    payload: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    created_at: datetime | None = _timestamp()
    published_at: datetime | None = _timestamp(nullable=True)
