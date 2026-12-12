"""HTTP request/response contracts (SQLModel non-table models = Pydantic models)."""

from datetime import datetime
from typing import Any

from pydantic import ConfigDict, field_validator
from sqlmodel import Field, SQLModel

from app.domain.models import Environment, Flag
from app.domain.validation import (
    DESCRIPTION_MAX_LENGTH,
    KEY_MAX_LENGTH,
    KEY_MIN_LENGTH,
    KEY_PATTERN,
    NAME_MAX_LENGTH,
)


class FlagCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")  # type: ignore[assignment]

    key: str = Field(
        min_length=KEY_MIN_LENGTH,
        max_length=KEY_MAX_LENGTH,
        description="Immutable identifier: lowercase letters, digits and single hyphens.",
        # SQLModel forwards these to Pydantic v2 (its own `regex=` argument is not enforced).
        schema_extra={"pattern": KEY_PATTERN, "examples": ["new-checkout"]},
    )
    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    description: str = Field(default="", max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        # Runs before the length check, so a whitespace-only name fails `min_length=1`.
        return value.strip() if isinstance(value, str) else value


class FlagToggle(SQLModel):
    model_config = ConfigDict(extra="forbid")  # type: ignore[assignment]

    enabled: bool
    version: int = Field(ge=1, description="The state version you last read (optimistic lock).")


class FlagStateRead(SQLModel):
    enabled: bool
    version: int
    updated_at: datetime


class FlagRead(SQLModel):
    key: str
    name: str
    description: str
    created_at: datetime
    updated_at: datetime
    states: dict[str, FlagStateRead]

    @classmethod
    def from_domain(cls, flag: Flag) -> "FlagRead":
        return cls(
            key=flag.key,
            name=flag.name,
            description=flag.description,
            created_at=flag.created_at,
            updated_at=flag.updated_at,
            states={
                env: FlagStateRead(enabled=s.enabled, version=s.version, updated_at=s.updated_at)
                for env, s in flag.states.items()
            },
        )


class EnvironmentRead(SQLModel):
    key: str
    name: str

    @classmethod
    def from_domain(cls, environment: Environment) -> "EnvironmentRead":
        return cls(key=environment.key, name=environment.name)


class ErrorDetail(SQLModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class ErrorBody(SQLModel):
    error: ErrorDetail


class SnapshotRead(SQLModel):
    environment: str
    flags: dict[str, bool]


class FlagEvaluation(SQLModel):
    key: str
    enabled: bool
