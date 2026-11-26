import asyncio
import os
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import delete

from app.application.link_creation import LinkCreation
from app.application.link_lifecycle import LinkLifecycle
from app.core.config import Settings
from app.domain.link_creation import NewLink
from app.domain.link_lifecycle import LinkUnavailableError
from app.infrastructure.database.models import ShortUrl
from app.infrastructure.database.runtime import Database, build_engine
from app.infrastructure.repositories.catalog import CatalogTransactions
from app.infrastructure.repositories.link_lifecycle import LifecycleTransactions
from app.infrastructure.repositories.links import LinkRepository
from app.schemas.link_creation import ClickCount


@pytest.mark.asyncio
async def test_clicks_are_atomic_owner_scoped_and_retained_after_expiry() -> None:
    dsn = os.getenv("URL_SHORTNER_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Requires a migrated disposable PostgreSQL database")
    engine = build_engine(Settings(database_url=SecretStr(dsn)))
    database = Database(engine, readiness_timeout=2)
    creation = LinkCreation(CatalogTransactions(database))
    lifecycle = LinkLifecycle(LifecycleTransactions(database))
    owner, stranger = uuid4(), uuid4()
    destination = "https://example.org/landing"
    try:
        link, initial = await creation.create_link(owner, NewLink("one", destination))
        other, _ = await creation.create_link(owner, NewLink("two", destination))
        assert initial.count == 0
        assert initial.short_url_id == link.id

        # A write that is rolled back must not be visible as a click.
        class Rollback(Exception):
            pass

        with pytest.raises(Rollback):
            async with database.transaction() as session:
                assert await LinkRepository(session).record_redirect(link.code)
                raise Rollback

        visits = 12
        destinations = await asyncio.gather(
            *(lifecycle.redirect(link.code) for _ in range(visits))
        )
        assert destinations == [destination] * visits
        await lifecycle.expire(owner, link.id)
        with pytest.raises(LinkUnavailableError):
            await lifecycle.redirect(link.code)
        with pytest.raises(LinkUnavailableError):
            await lifecycle.redirect(f"missing-{uuid4()}")

        first = await creation.list_counters(owner, None, 1)
        assert first.next_after is not None
        second = await creation.list_counters(owner, first.next_after, 1)
        assert second.next_after is None
        counters = {
            item.short_url_id: ClickCount.model_validate(item)
            for item in (*first.items, *second.items)
        }
        assert counters[link.id].id == initial.id
        assert counters[link.id].count == visits
        assert counters[link.id].updated_at >= initial.updated_at
        assert counters[other.id].count == 0
        assert (await creation.list_counters(stranger, None, 100)).items == ()
    finally:
        try:
            await remove_links(database, owner)
        finally:
            await engine.dispose()


async def remove_links(database: Database, owner: UUID) -> None:
    async with database.transaction() as session:
        await session.execute(delete(ShortUrl).where(ShortUrl.owner_id == owner))
