from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from secrets import token_urlsafe
from typing import Protocol
from uuid import UUID, uuid4

from app.domain.errors import DatabaseError, ResourceNotFoundError, ValidationError
from app.domain.link_creation import LinkCounter, NamedResource, NewLink, ShortLink


class Catalog(Protocol):
    async def add_group(self, owner: UUID, name: str) -> NamedResource: ...

    async def has_group(self, owner: UUID, group_id: UUID) -> bool: ...

    async def insert_link(
        self, owner: UUID, draft: NewLink, link_id: UUID, code: str
    ) -> ShortLink | None: ...

    async def add_counter(self, link: ShortLink) -> LinkCounter: ...

    async def groups(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Sequence[NamedResource]: ...

    async def links(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Sequence[ShortLink]: ...

    async def counters(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Sequence[LinkCounter]: ...


type Transaction = Callable[[], AbstractAsyncContextManager[Catalog]]
MAX_PAGE_SIZE = 100
CODE_ATTEMPTS = 4


@dataclass(frozen=True, slots=True)
class Page[T: NamedResource]:
    items: tuple[T, ...]
    next_after: UUID | None


def page_size(limit: int) -> int:
    if not 1 <= limit <= MAX_PAGE_SIZE:
        raise ValidationError()
    return limit + 1


def page[T: NamedResource](rows: Sequence[T], limit: int) -> Page[T]:
    items = tuple(rows[:limit])
    return Page(items, items[-1].id if len(rows) > limit else None)


def new_code() -> str:
    return token_urlsafe(16)


class LinkCreation:
    def __init__(
        self, transaction: Transaction, *, generate_code: Callable[[], str] = new_code
    ) -> None:
        self.transaction = transaction
        self.generate_code = generate_code

    async def create_group(self, owner: UUID, name: str) -> NamedResource:
        async with self.transaction() as catalog:
            return await catalog.add_group(owner, name)

    async def create_link(
        self, owner: UUID, draft: NewLink
    ) -> tuple[ShortLink, LinkCounter]:
        expires_at = draft.expires_at
        if expires_at is not None and (
            expires_at.utcoffset() is None or expires_at <= datetime.now(UTC)
        ):
            raise ValidationError()
        async with self.transaction() as catalog:
            if draft.group_id is not None and not await catalog.has_group(
                owner, draft.group_id
            ):
                raise ResourceNotFoundError()
            link_id = uuid4()
            for _ in range(CODE_ATTEMPTS):
                link = await catalog.insert_link(
                    owner, draft, link_id, self.generate_code()
                )
                if link is not None:
                    return link, await catalog.add_counter(link)
            raise DatabaseError(metadata={"reason": "short code allocation exhausted"})

    async def list_groups(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Page[NamedResource]:
        size = page_size(limit)
        async with self.transaction() as catalog:
            return page(await catalog.groups(owner, after, size), limit)

    async def list_links(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Page[ShortLink]:
        size = page_size(limit)
        async with self.transaction() as catalog:
            return page(await catalog.links(owner, after, size), limit)

    async def list_counters(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Page[LinkCounter]:
        size = page_size(limit)
        async with self.transaction() as catalog:
            return page(await catalog.counters(owner, after, size), limit)
