from collections.abc import Awaitable, Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.domain.errors import AuthenticationError

type VerifyBearer = Callable[[str], Awaitable[UUID | None]]
type ResolveOwner = Callable[..., Awaitable[UUID]]


def link_owner(verify: VerifyBearer) -> ResolveOwner:
    bearer = HTTPBearer(auto_error=False)

    async def owner(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> UUID:
        if credentials is None:
            raise AuthenticationError()
        principal = await verify(credentials.credentials)
        if principal is None:
            raise AuthenticationError()
        return principal

    return owner
