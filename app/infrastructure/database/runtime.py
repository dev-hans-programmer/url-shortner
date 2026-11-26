import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.domain.errors import DatabaseError


def build_engine(settings: Settings) -> AsyncEngine:
    if settings.database_url is None:
        raise ValueError("URL_SHORTNER_DATABASE_URL is required for database access")
    timeout = settings.database_timeout_seconds
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.database_pool_size,
        max_overflow=0,
        pool_timeout=timeout,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"timeout": timeout, "command_timeout": timeout},
    )


class Database:
    def __init__(self, engine: AsyncEngine, readiness_timeout: float) -> None:
        self.engine = engine
        self.readiness_timeout = readiness_timeout
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self.sessions.begin() as session:
                yield session
        except SQLAlchemyError as exc:
            raise DatabaseError() from exc

    async def ready(self) -> bool:
        try:
            async with asyncio.timeout(self.readiness_timeout):
                async with self.engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
        except (SQLAlchemyError, TimeoutError, OSError):
            return False
        return True
