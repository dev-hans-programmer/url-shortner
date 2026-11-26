from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.link_lifecycle import LinkLifecycleStore
from app.domain.errors import DatabaseError
from app.infrastructure.database.models import ClickCount, ShortUrl, UrlShorteningThat
from app.infrastructure.database.runtime import Database


class LinkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, row: UrlShorteningThat | ShortUrl | ClickCount) -> None:
        self.session.add(row)
        await self.session.flush()
        await self.session.refresh(row)

    async def record_redirect(self, code: str) -> str | None:
        link = await self.session.scalar(
            select(ShortUrl).where(ShortUrl.code == code).with_for_update()
        )
        if link is None:
            return None
        if link.expires_at is not None:
            active = await self.session.scalar(
                select(ShortUrl.expires_at > func.clock_timestamp()).where(
                    ShortUrl.id == link.id
                )
            )
            if not active:
                return None
        counter = await self.session.scalar(
            update(ClickCount)
            .where(ClickCount.short_url_id == link.id)
            .values(count=ClickCount.count + 1, updated_at=func.clock_timestamp())
            .returning(ClickCount.id)
        )
        if counter is None:
            raise DatabaseError()
        return link.original_url

    async def expire(self, owner_id: UUID, link_id: UUID) -> bool:
        link = await self.session.scalar(
            select(ShortUrl)
            .where(ShortUrl.id == link_id, ShortUrl.owner_id == owner_id)
            .with_for_update()
        )
        if link is None:
            return False
        now = func.clock_timestamp()
        await self.session.execute(
            update(ShortUrl)
            .where(
                ShortUrl.id == link.id,
                (ShortUrl.expires_at.is_(None)) | (ShortUrl.expires_at > now),
            )
            .values(expires_at=now, updated_at=now)
        )
        return True


class LifecycleTransactions:
    def __init__(self, database: Database) -> None:
        self.database = database

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[LinkLifecycleStore]:
        async with self.database.transaction() as session:
            yield LinkRepository(session)
