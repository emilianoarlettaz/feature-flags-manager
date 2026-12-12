"""Domain types. Plain dataclasses: no framework, ORM or transport dependencies."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Environment:
    id: int
    key: str
    name: str


@dataclass(frozen=True)
class FlagState:
    environment_key: str
    enabled: bool
    version: int
    updated_at: datetime


@dataclass(frozen=True)
class Flag:
    id: int
    key: str
    name: str
    description: str
    created_at: datetime
    updated_at: datetime
    states: dict[str, FlagState] = field(default_factory=dict)


@dataclass(frozen=True)
class AuditEvent:
    event_type: str
    aggregate_key: str
    payload: dict[str, Any]
