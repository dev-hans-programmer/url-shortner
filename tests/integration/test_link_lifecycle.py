import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.link_creation import LinkCreation
from app.application.link_lifecycle import LinkLifecycle
from app.domain.link_creation import NewLink
from app.domain.link_lifecycle import LinkUnavailableError
from app.infrastructure.database.models import ClickCount, ShortUrl
from app.infrastructure.database.runtime import Database
from app.infrastructure.repositories.catalog import CatalogTransactions
from app.infrastructure.repositories.link_lifecycle import LifecycleTransactions


@pytest.mark.asyncio
async def test_database_redirects_and_expiry() -> None:
    dsn = os.getenv("URL_SHORTNER_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Requires a migrated PostgreSQL test database")
    engine = create_async_engine(dsn, pool_size=4, max_overflow=0)
    database = Database(engine, readiness_timeout=2)
    creator = LinkCreation(CatalogTransactions(database))
    lifecycle = LinkLifecycle(LifecycleTransactions(database))
    owner = uuid4()
    destination = "https://example.org/"
    try:
        link, counter = await creator.create_link(owner, NewLink("test", destination))
        with pytest.raises(LinkUnavailableError):
            await lifecycle.expire(uuid4(), link.id)
        redirects = await asyncio.gather(
            *(lifecycle.redirect(link.code) for _ in range(8))
        )
        assert redirects == [destination] * 8

        # Race one redirect against an explicit expiry. Either ordering is valid,
        # but only a redirect that succeeded may have incremented the counter.
        async def racing_redirect() -> bool:
            try:
                await lifecycle.redirect(link.code)
            except LinkUnavailableError:
                return False
            return True

        clicked, _ = await asyncio.gather(
            racing_redirect(), lifecycle.expire(owner, link.id)
        )
        await lifecycle.expire(owner, link.id)
        with pytest.raises(LinkUnavailableError):
            await lifecycle.redirect(link.code)
        async with database.transaction() as session:
            assert await session.scalar(
                select(ClickCount.count).where(ClickCount.id == counter.id)
            ) == 8 + int(clicked)

        scheduled, _ = await creator.create_link(
            owner, NewLink("scheduled", destination)
        )
        async with database.transaction() as session:
            await session.execute(
                update(ShortUrl)
                .where(ShortUrl.id == scheduled.id)
                .values(expires_at=func.statement_timestamp())
            )
        with pytest.raises(LinkUnavailableError):
            await lifecycle.redirect(scheduled.code)
    finally:
        try:
            async with database.transaction() as session:
                await session.execute(
                    delete(ShortUrl).where(ShortUrl.owner_id == owner)
                )
        finally:
            await engine.dispose()
