from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class NamedResource:
    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ShortLink(NamedResource):
    code: str
    original_url: str
    group_id: UUID | None
    expires_at: datetime | None


@dataclass(frozen=True, slots=True)
class LinkCounter(NamedResource):
    short_url_id: UUID
    count: int


@dataclass(frozen=True, slots=True)
class NewLink:
    name: str
    original_url: str
    group_id: UUID | None = None
    expires_at: datetime | None = None
