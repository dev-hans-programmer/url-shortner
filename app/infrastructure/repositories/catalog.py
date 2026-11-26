from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.link_creation import MAX_PAGE_SIZE, Catalog
from app.domain.link_creation import LinkCounter, NamedResource, NewLink, ShortLink
from app.infrastructure.database.models import ClickCount, ShortUrl, UrlShorteningThat
from app.infrastructure.database.runtime import Database
from app.infrastructure.repositories.links import LinkRepository


def group_view(row: UrlShorteningThat) -> NamedResource:
    return NamedResource(row.id, row.name, row.created_at, row.updated_at)


def link_view(row: ShortUrl) -> ShortLink:
    return ShortLink(
        row.id,
        row.name,
        row.created_at,
        row.updated_at,
        row.code,
        row.original_url,
        row.group_id,
        row.expires_at,
    )


def counter_view(row: ClickCount) -> LinkCounter:
    return LinkCounter(
        row.id, row.name, row.created_at, row.updated_at, row.short_url_id, row.count
    )


class PostgresCatalog:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.writer = LinkRepository(session)

    async def add_group(self, owner: UUID, name: str) -> NamedResource:
        row = UrlShorteningThat(id=uuid4(), owner_id=owner, name=name)
        await self.writer.add(row)
        return group_view(row)

    async def has_group(self, owner: UUID, group_id: UUID) -> bool:
        query = (
            select(UrlShorteningThat.id)
            .where(
                UrlShorteningThat.owner_id == owner, UrlShorteningThat.id == group_id
            )
            .with_for_update(read=True, key_share=True)
        )
        return await self.session.scalar(query) is not None

    async def insert_link(
        self, owner: UUID, draft: NewLink, link_id: UUID, code: str
    ) -> ShortLink | None:
        query = (
            insert(ShortUrl)
            .values(
                id=link_id,
                owner_id=owner,
                name=draft.name,
                original_url=draft.original_url,
                group_id=draft.group_id,
                expires_at=draft.expires_at,
                code=code,
            )
            .on_conflict_do_nothing(index_elements=[ShortUrl.code])
            .returning(ShortUrl)
        )
        row = await self.session.scalar(query)
        return link_view(row) if row is not None else None

    async def add_counter(self, link: ShortLink) -> LinkCounter:
        row = ClickCount(id=uuid4(), short_url_id=link.id, name=link.name, count=0)
        await self.writer.add(row)
        return counter_view(row)

    async def groups(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Sequence[NamedResource]:
        query = select(UrlShorteningThat).where(UrlShorteningThat.owner_id == owner)
        if after is not None:
            query = query.where(UrlShorteningThat.id > after)
        rows = await self.session.scalars(
            query.order_by(UrlShorteningThat.id).limit(_read_limit(limit))
        )
        return tuple(map(group_view, rows))

    async def links(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Sequence[ShortLink]:
        query = select(ShortUrl).where(ShortUrl.owner_id == owner)
        if after is not None:
            query = query.where(ShortUrl.id > after)
        rows = await self.session.scalars(
            query.order_by(ShortUrl.id).limit(_read_limit(limit))
        )
        return tuple(map(link_view, rows))

    async def counters(
        self, owner: UUID, after: UUID | None, limit: int
    ) -> Sequence[LinkCounter]:
        query = select(ClickCount).join(ShortUrl).where(ShortUrl.owner_id == owner)
        if after is not None:
            query = query.where(ClickCount.id > after)
        rows = await self.session.scalars(
            query.order_by(ClickCount.id).limit(_read_limit(limit))
        )
        return tuple(map(counter_view, rows))


def _read_limit(limit: int) -> int:
    return min(max(limit, 1), MAX_PAGE_SIZE + 1)


class CatalogTransactions:
    def __init__(self, database: Database) -> None:
        self.database = database

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[Catalog]:
        async with self.database.transaction() as session:
            yield PostgresCatalog(session)
