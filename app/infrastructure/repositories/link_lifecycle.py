from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.application.link_lifecycle import LinkLifecycleStore
from app.infrastructure.database.runtime import Database
from app.infrastructure.repositories.links import LinkRepository


class LifecycleTransactions:
    def __init__(self, database: Database) -> None:
        self.database = database

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[LinkLifecycleStore]:
        async with self.database.transaction() as session:
            yield LinkRepository(session)
