from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Protocol
from uuid import UUID

from app.domain.link_lifecycle import LinkUnavailableError


class LinkLifecycleStore(Protocol):
    async def record_redirect(self, code: str) -> str | None: ...

    async def expire(self, owner_id: UUID, link_id: UUID) -> bool: ...


type LifecycleTransaction = Callable[
    [], AbstractAsyncContextManager[LinkLifecycleStore]
]


class LinkLifecycle:
    def __init__(self, transaction: LifecycleTransaction) -> None:
        self.transaction = transaction

    async def redirect(self, code: str) -> str:
        async with self.transaction() as links:
            destination = await links.record_redirect(code)
            if destination is None:
                raise LinkUnavailableError()
        return destination

    async def expire(self, owner_id: UUID, link_id: UUID) -> None:
        async with self.transaction() as links:
            if not await links.expire(owner_id, link_id):
                raise LinkUnavailableError()
